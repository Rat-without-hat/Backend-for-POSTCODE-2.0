"""Финансы: счета, план-факт, аномалии, посещаемость."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, UniqueConstraint, text
from sqlmodel import Field, SQLModel

from .base import TimestampMixin, enum_type, timestamp_field
from .enums import AnomalyType, BillStatus, ResourceType


class VisitorTraffic(SQLModel, table=True):
    """Посещаемость для расчёта удельных затрат на 1 клиента."""

    __tablename__ = "visitor_traffic"
    __table_args__ = (
        CheckConstraint("month BETWEEN 1 AND 12"),
        CheckConstraint("visitors_count >= 0"),
        CheckConstraint("operations_count >= 0"),
        UniqueConstraint("ops_index", "year", "month"),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    year: int
    month: int = Field(ge=1, le=12)
    visitors_count: int = Field(ge=0)
    operations_count: int | None = Field(default=None, ge=0)


class Bill(TimestampMixin, table=True):
    """Счета поставщиков и сверка с расчётом системы (OCR)."""

    __tablename__ = "bills"
    __table_args__ = (
        CheckConstraint("month BETWEEN 1 AND 12"),
        CheckConstraint("ocr_confidence BETWEEN 0 AND 100"),
        UniqueConstraint(
            "ops_index",
            "resource_type",
            "year",
            "month",
            "bill_number",
            name="bills_ops_resource_period_number_key",
        ),
        Index("idx_bills_ops_period", "ops_index", "year", "month"),
        Index("idx_bills_status", "status"),
        Index("idx_bills_due", "due_date", postgresql_where=text("status <> 'paid'")),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    supplier_id: int | None = Field(default=None, foreign_key="suppliers.id")
    resource_type: ResourceType = Field(
        sa_type=enum_type(ResourceType, "resourcetype"),
    )
    year: int
    month: int = Field(ge=1, le=12)
    bill_number: str | None = Field(default=None, max_length=100)
    calculated_amount: Decimal | None = Field(
        default=None, max_digits=12, decimal_places=2
    )
    invoice_amount: Decimal | None = Field(
        default=None, max_digits=12, decimal_places=2
    )
    vat_amount: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    ocr_confidence: Decimal | None = Field(default=None, max_digits=5, decimal_places=2)
    status: BillStatus = Field(
        default=BillStatus.PENDING_REVIEW,
        sa_type=enum_type(BillStatus, "billstatus"),
    )
    due_date: date | None = None
    paid_at: datetime | None = None
    penalty_applied: bool = False
    penalty_coefficient: Decimal = Field(
        default=Decimal("1.50"), max_digits=4, decimal_places=2
    )
    penalty_amount: Decimal | None = Field(
        default=None, max_digits=12, decimal_places=2
    )
    file_path: str | None = Field(default=None, max_length=500)
    notes: str | None = None


class Plan(SQLModel, table=True):
    """Плановые показатели (план-факт анализ)."""

    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint("month BETWEEN 1 AND 12"),
        UniqueConstraint("ops_index", "resource_type", "year", "month"),
        Index("idx_plans_ops_period", "ops_index", "year", "month"),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    resource_type: ResourceType = Field(
        sa_type=enum_type(ResourceType, "resourcetype"),
    )
    year: int
    month: int = Field(ge=1, le=12)
    planned_consumption: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=3
    )
    planned_amount_rub: Decimal | None = Field(
        default=None, max_digits=14, decimal_places=2
    )
    approved_by: int | None = None
    approved_at: datetime | None = None
    notes: str | None = None
    created_at: datetime | None = timestamp_field()


class Anomaly(SQLModel, table=True):
    """Выявленные аномалии потребления и перерасход."""

    __tablename__ = "anomalies"
    __table_args__ = (
        CheckConstraint("severity BETWEEN 1 AND 5"),
        Index("idx_anomalies_ops", "ops_index", "detected_at"),
        Index("idx_anomalies_type", "anomaly_type", "detected_at"),
        Index(
            "idx_anomalies_unresolved",
            "ops_index",
            postgresql_where=text("resolved_at IS NULL"),
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    reading_id: int | None = Field(default=None, foreign_key="readings.id")
    anomaly_type: AnomalyType = Field(
        sa_type=enum_type(AnomalyType, "anomalytype"),
    )
    metric_name: str = Field(max_length=100)
    baseline_value: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=3
    )
    actual_value: Decimal | None = Field(default=None, max_digits=15, decimal_places=3)
    deviation_pct: Decimal | None = Field(default=None, max_digits=7, decimal_places=2)
    deviation_sigma: Decimal | None = Field(
        default=None, max_digits=7, decimal_places=2
    )
    period_start: date | None = None
    period_end: date | None = None
    severity: int | None = Field(default=None, ge=1, le=5)
    description: str | None = None
    detected_at: datetime | None = timestamp_field()
    resolved_at: datetime | None = None
    resolved_by: int | None = None
    resolution: str | None = None
    is_confirmed: bool = False
