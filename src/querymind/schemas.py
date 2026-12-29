"""Public API contract and internal analysis contracts."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from .config import DEFAULT_DIALECT, MAX_SCHEMA_LENGTH, MAX_QUESTION_LENGTH


class SQLRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    database_context: str = Field(max_length=MAX_SCHEMA_LENGTH)
    question: str = Field(max_length=MAX_QUESTION_LENGTH)
    dialect: Literal["sqlite", "mysql", "postgres"] = DEFAULT_DIALECT


class SQLResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sql_query: str
    explanation: str
    tables_used: list[str]
    conditions_applied: list[str]


class IntentAnalysis(BaseModel):
    intent: Literal["read_only", "unsafe", "unrelated", "unclear"]
    reason: str


class SchemaAnalysis(BaseModel):
    sufficient: bool
    missing_details: list[str]


class AmbiguityAnalysis(BaseModel):
    clear: bool
    unclear_conditions: list[str]


class ComplexityAnalysis(BaseModel):
    kind: Literal["simple", "aggregation", "join", "advanced"]


class SQLValidationResult(BaseModel):
    is_valid: bool
    message: str
    errors: list[str] = Field(default_factory=list)
    tables_used: list[str] = Field(default_factory=list)
    conditions_applied: list[str] = Field(default_factory=list)
