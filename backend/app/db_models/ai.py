"""ИИ-рекомендации, сценарии моделирования, гибкие справочники."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Column, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .base import enum_type, timestamp_field
from .enums import FieldType, RecommendationStatus


class AIRecommendation(SQLModel, table=True):
    """Рекомендации по экономии с объяснением и эффектом в рублях."""

    __tablename__ = "ai_recommendations"
    __table_args__ = (
        CheckConstraint("payback_months IS NULL OR payback_months >= 0"),
        CheckConstraint("confidence BETWEEN 0 AND 100"),
        Index("idx_recommendations_ops", "ops_index"),
        Index("idx_recommendations_status", "status"),
        Index("idx_recommendations_decided", "decided_by_user_id", "decided_at"),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    recommendation_type: str = Field(max_length=100)
    issue_description: str
    action_description: str
    legal_reference: str | None = Field(default=None, max_length=255)
    capex_rub: Decimal | None = Field(default=None, max_digits=14, decimal_places=2)
    opex_savings_rub: Decimal | None = Field(
        default=None, max_digits=14, decimal_places=2
    )
    payback_months: int | None = Field(default=None, ge=0)
    calculation: dict = Field(
        default_factory=dict, sa_column=Column(JSONB, server_default="{}")
    )
    confidence: Decimal | None = Field(default=None, max_digits=5, decimal_places=2)
    model_name: str | None = Field(default=None, max_length=100)
    status: RecommendationStatus = Field(
        default=RecommendationStatus.NEW,
        sa_type=enum_type(RecommendationStatus, "recommendationstatus"),
    )
    decided_by_user_id: int | None = Field(
        default=None, foreign_key="users.id", ondelete="SET NULL"
    )
    decided_at: datetime | None = None
    rejection_reason: str | None = None
    generated_at: datetime | None = timestamp_field()
    updated_at: datetime | None = timestamp_field()


class Scenario(SQLModel, table=True):
    """Сценарное моделирование: рост тарифа, замена оборудования и т.п."""

    __tablename__ = "scenarios"
    __table_args__ = (
        Index("idx_scenarios_active", "is_active", postgresql_where=text("is_active = TRUE")),
    )

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=255)
    description: str | None = None
    created_by: int | None = Field(default=None, foreign_key="users.id")
    parameters: dict = Field(
        default_factory=dict, sa_column=Column(JSONB, server_default="{}")
    )
    results: dict = Field(
        default_factory=dict, sa_column=Column(JSONB, server_default="{}")
    )
    is_active: bool = True
    created_at: datetime | None = timestamp_field()


class Dictionary(SQLModel, table=True):
    """Пользовательские справочники (без программиста)."""

    __tablename__ = "dictionaries"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=255)
    description: str | None = None
    is_system: bool = False
    created_at: datetime | None = timestamp_field()


class DictionaryItem(SQLModel, table=True):
    """Элементы справочника."""

    __tablename__ = "dictionary_items"
    __table_args__ = (UniqueConstraint("dictionary_id", "value"),)

    id: int | None = Field(default=None, primary_key=True)
    dictionary_id: int = Field(foreign_key="dictionaries.id", ondelete="CASCADE")
    value: str = Field(max_length=255)
    display_order: int = 0
    is_active: bool = True


class CustomFieldDefinition(SQLModel, table=True):
    """Схема кастомных полей для JSONB custom_attributes."""

    __tablename__ = "custom_field_definitions"
    __table_args__ = (
        CheckConstraint(
            "field_type IN ('string', 'number', 'date', 'boolean', 'select')"
        ),
        CheckConstraint(
            "field_type <> 'select' OR dictionary_id IS NOT NULL "
            "OR COALESCE(jsonb_typeof(options) = 'object' AND options <> '{}'::jsonb, FALSE)"
        ),
        UniqueConstraint("entity_type", "field_name"),
    )

    id: int | None = Field(default=None, primary_key=True)
    entity_type: str = Field(max_length=50)
    field_name: str = Field(max_length=100)
    field_label: str = Field(max_length=255)
    field_type: FieldType = Field(
        sa_type=enum_type(FieldType, "fieldtype"),
    )
    dictionary_id: int | None = Field(default=None, foreign_key="dictionaries.id")
    is_required: bool = False
    is_active: bool = True
    default_value: str | None = None
    options: dict = Field(
        default_factory=dict, sa_column=Column(JSONB, server_default="{}")
    )
    sort_order: int = 0
    created_at: datetime | None = timestamp_field()
