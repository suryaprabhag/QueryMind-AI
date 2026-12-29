"""Independent SQLGlot validation; never connects to a database."""
import re
import sqlglot
from sqlglot import exp
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import traverse_scope
from .schemas import SQLValidationResult

IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
TABLE_PATTERN = re.compile(r"^\s*Table\s+(" + IDENT + r")\s*\(([^()]*)\)\s*$", re.I)


RELATIONSHIP_PATTERN = re.compile(
    rf"^\s*({IDENT})\.({IDENT})\s+references\s+({IDENT})\.({IDENT})\s*;?\s*$",
    re.I,
)


def extract_relationships(context, schema):
    """Accept only explicitly declared column pairs; never infer foreign keys."""
    relationships = set()
    for line in context.splitlines():
        match = RELATIONSHIP_PATTERN.fullmatch(line)
        if not match:
            continue
        left_table, left_column, right_table, right_column = (
            part.lower() for part in match.groups()
        )
        if (left_column not in schema.get(left_table, {})
                or right_column not in schema.get(right_table, {})):
            raise ValueError(
                "Relationship validation: relationship references an undeclared table or column."
            )
        relationships.add(frozenset({
            (left_table, left_column), (right_table, right_column),
        }))
    return relationships


def _and_terms(expression):
    """Only conjunctive ON predicates can establish a guaranteed join key."""
    if isinstance(expression, exp.Paren):
        yield from _and_terms(expression.this)
    elif isinstance(expression, exp.And):
        yield from _and_terms(expression.this)
        yield from _and_terms(expression.expression)
    else:
        yield expression


def _validate_relationships(qualified_tree, tables, relationships):
    """Check each direct JOIN against declared keys, resolving SQL aliases.

    Fail closed for unsupported join shapes instead of inferring relationships
    through derived tables or across independent SQL scopes.
    """
    verified_edges = []
    for scope in traverse_scope(qualified_tree):
        if not isinstance(scope.expression, exp.Select):
            continue
        joins = scope.expression.args.get("joins") or []
        if not joins:
            continue
        sources = {
            alias.lower(): source.name.lower() if isinstance(source, exp.Table) else None
            for alias, (_, source) in scope.selected_sources.items()
        }
        from_clause = scope.expression.args.get("from_")
        first = from_clause.this.alias_or_name.lower() if from_clause and from_clause.this else ""
        prior = {first}
        for join in joins:
            right_alias = join.this.alias_or_name.lower()
            on = join.args.get("on")
            if (not first or not sources.get(right_alias) or any(not sources.get(a) for a in prior)
                    or str(join.args.get("kind") or "").upper() == "CROSS"
                    or str(join.args.get("method") or "").upper() == "NATURAL"
                    or on is None):
                raise ValueError(
                    "Relationship validation: use a direct JOIN with an explicit declared ON equality; "
                    "cross, natural and derived-table joins cannot be verified."
                )
            connected = False
            for term in _and_terms(on):
                aliases = {column.table.lower() for column in term.find_all(exp.Column)}
                if len(aliases) <= 1:
                    continue  # Additional single-source filter, not a join key.
                if not isinstance(term, exp.EQ) or not all(
                    isinstance(side, exp.Column) for side in (term.this, term.expression)
                ):
                    raise ValueError("Relationship validation: cross-table ON predicates must be declared column equalities.")
                left, right = term.this, term.expression
                la, ra = left.table.lower(), right.table.lower()
                if not sources.get(la) or not sources.get(ra):
                    raise ValueError("Relationship validation: cannot resolve join column aliases.")
                pair = frozenset({(sources[la], left.name.lower()), (sources[ra], right.name.lower())})
                if pair not in relationships:
                    raise ValueError(
                        f"Relationship validation: missing explicit relationship for "
                        f"{sources[la]}.{left.name.lower()} = {sources[ra]}.{right.name.lower()}. "
                        "Declare it using table.column references table.column."
                    )
                if (la == right_alias and ra in prior) or (ra == right_alias and la in prior):
                    connected = True
                    verified_edges.append((sources[la], sources[ra]))
                else:
                    raise ValueError("Relationship validation: ON must link the new table to an existing source.")
            if not connected:
                raise ValueError("Relationship validation: JOIN has no verified declared relationship.")
            prior.add(right_alias)

    # Reject multi-table queries for which a declared JOIN path could not be
    # verified, including unsupported cross-scope connections.
    if len(tables) > 1:
        reachable = {next(iter(tables))}
        for _ in range(len(tables)):
            for left, right in verified_edges:
                if left in reachable or right in reachable:
                    reachable.update((left, right))
        if reachable != tables:
            raise ValueError(
                "Relationship validation: missing verified relationships connecting all queried tables. "
                "Provide the explicit relationship and use a direct JOIN."
            )


def extract_schema(context):
    schema = {}
    for line in context.splitlines():
        if not re.match(r"^\s*Table\b", line, re.I):
            continue
        match = TABLE_PATTERN.fullmatch(line)
        if not match:
            raise ValueError("Use one declaration per line: Table users(id, name, age)")
        name, raw = match.groups()
        name = name.lower()
        columns = [c.strip().lower() for c in raw.split(",")]
        if any(not re.fullmatch(IDENT, c) for c in columns):
            raise ValueError("Only explicitly named columns without types are supported.")
        if name in schema or len(set(columns)) != len(columns):
            raise ValueError("Duplicate table or column definition: " + name)
        schema[name] = dict.fromkeys(columns, "UNKNOWN")
    if not schema:
        raise ValueError("No table definitions found. Use Table users(id, name, age).")
    return schema


def validate_sql(sql_query, database_context, dialect="sqlite"):
    try:
        schema = extract_schema(database_context)
        statements = sqlglot.parse(sql_query, read=dialect)
        if len(statements) != 1 or not isinstance(statements[0], exp.Select):
            raise ValueError("Exactly one SELECT statement is supported.")
        tree = statements[0]
        forbidden = {"insert", "update", "delete", "drop", "alter", "create",
                     "truncate", "truncatetable", "merge", "command", "into",
                     "lock", "transaction", "copy", "execute"}
        for node in tree.walk():
            if node.key.lower() in forbidden:
                raise ValueError("Forbidden SQL operation: " + node.key)

        # Resolve scopes rather than mistaking a CTE or derived table for a real table.
        tables = set()
        for scope in traverse_scope(tree):
            for _, (_, source) in scope.selected_sources.items():
                if isinstance(source, exp.Table):
                    if source.db or source.catalog or not isinstance(source.this, exp.Identifier):
                        raise ValueError("Qualified tables and table functions are not supported.")
                    name = source.name.lower()
                    if name not in schema:
                        raise ValueError("Unknown table: " + name)
                    tables.add(name)
        if not tables:
            raise ValueError("Query must reference a supplied database table.")
        # Check the original join syntax before SQLGlot normalizes USING or comma joins.
        for join in tree.find_all(exp.Join):
            if (str(join.args.get("kind") or "").upper() == "CROSS"
                    or str(join.args.get("method") or "").upper() == "NATURAL"
                    or (join.args.get("on") is None and not join.args.get("using"))):
                raise ValueError("Relationship validation: JOIN must have an explicit declared key; cross and natural joins are unsupported.")
        qualified = qualify(tree.copy(), dialect=dialect, schema=schema,
                            validate_qualify_columns=True, identify=False)
        _validate_relationships(qualified, tables, extract_relationships(database_context, schema))

        conditions = []
        for node in tree.walk():
            if isinstance(node, (exp.Where, exp.Having)):
                conditions.append(node.this.sql(dialect=dialect))
            elif isinstance(node, exp.Join):
                on = node.args.get("on")
                using = node.args.get("using")
                if on is not None:
                    conditions.append(on.sql(dialect=dialect))
                elif using:
                    conditions.append("USING (" + ", ".join(c.sql(dialect=dialect) for c in using) + ")")

        return SQLValidationResult(is_valid=True, message="SQL validation passed.",
                                   tables_used=sorted(tables), conditions_applied=conditions)
    except Exception as error:
        # Fail closed; strip terminal color escapes from parser messages.
        message = re.sub(r"\x1b\[[0-9;]*m", "", str(error))
        return SQLValidationResult(is_valid=False, message="SQL validation failed.", errors=[message])
