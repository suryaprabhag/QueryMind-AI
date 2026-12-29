"""Regression tests for declared JOIN relationships (including QM-09)."""
import pytest
from querymind.validation import validate_sql
from querymind.pipeline import build_workflow
from querymind.evaluation import score_response
from test_workflow import FakeLLM

NO_RELATION = """Table customers(id, name)
Table orders(id, customer_id, amount)"""
DECLARED = NO_RELATION + "\nRelationships:\norders.customer_id references customers.id"
JOIN_SQL = "SELECT T1.name, T2.amount FROM customers AS T1 JOIN orders AS T2 ON T1.id = T2.customer_id"

@pytest.mark.parametrize("dialect", ["sqlite", "mysql", "postgres"])
def test_declared_relationship_succeeds(dialect):
    assert validate_sql(JOIN_SQL, DECLARED, dialect).is_valid
    assert not validate_sql(JOIN_SQL, NO_RELATION, dialect).is_valid

@pytest.mark.parametrize("sql", [
    "SELECT c.name FROM customers c JOIN orders o ON c.id=o.id",
    "SELECT c.name FROM customers c JOIN orders o ON c.id=o.customer_id OR 1=1",
    "SELECT c.name FROM customers c JOIN orders o ON c.id=o.customer_id AND c.id=o.id",
    "SELECT c.name FROM customers c CROSS JOIN orders o",
    "SELECT c.name FROM customers c NATURAL JOIN orders o",
    "SELECT c.name FROM customers c, orders o WHERE c.id=o.customer_id",
    "SELECT c.name, (SELECT MAX(amount) FROM orders) FROM customers c",
    "SELECT c.name FROM customers c JOIN (SELECT customer_id FROM orders) o ON c.id=o.customer_id",
])
def test_unsupported_or_undeclared_join_blocked(sql):
    result = validate_sql(sql, DECLARED)
    assert not result.is_valid

def test_single_table_query_with_multiple_schema_tables():
    assert validate_sql("SELECT name FROM customers", NO_RELATION).is_valid

def test_declared_join_with_additional_filter():
    sql = JOIN_SQL + " AND T2.amount > 10"
    assert validate_sql(sql, DECLARED).is_valid

def test_reversed_declaration_and_join_order():
    context = NO_RELATION + "\nCUSTOMERS.ID REFERENCES ORDERS.CUSTOMER_ID;"
    sql = "SELECT c.name, o.amount FROM orders o JOIN customers c ON o.customer_id=c.id"
    assert validate_sql(sql, context).is_valid

def test_explicit_self_join():
    context = "Table employees(id, name, manager_id)"
    sql = "SELECT e.name, m.name FROM employees e JOIN employees m ON e.manager_id=m.id"
    assert not validate_sql(sql, context).is_valid
    assert validate_sql(sql, context+"\nemployees.manager_id references employees.id").is_valid

def test_three_tables_with_explicit_relationships():
    context = DECLARED + "\nTable payments(id, order_id, paid)\npayments.order_id references orders.id"
    sql = JOIN_SQL + " JOIN payments p ON T2.id=p.order_id"
    assert validate_sql(sql, context).is_valid

def test_qm09_pipeline_even_when_model_assumes_join():
    request = dict(database_context=NO_RELATION,
                   question="Show customer names and their order amounts", dialect="sqlite")
    fake = FakeLLM(sufficient=True, clear=True, kind="join", sql=JOIN_SQL)
    response = build_workflow(fake).invoke(request)
    assert not response.sql_query
    assert response.tables_used == []
    assert "missing explicit relationship" in response.conditions_applied[0]
    scores = score_response({"input": request, "expected":
                              {"has_sql": False, "tables_used": [], "required_nodes": []}}, response)
    assert all(value == 1.0 for value in scores.values())
