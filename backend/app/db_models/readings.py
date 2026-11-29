"""Показания, начисления (snapshot ставки) и партии импорта."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Column, Computed, Index, Numeric, UniqueConstraint
from sqlmodel import Field, SQLModel

from .base import TimestampMixin, enum_type, timestamp_field
from .enums import ImportStatus, ResourceType, TariffZone


class ImportBatch(SQLModel, table=True):
    """Журнал загрузки файлов (CSV/XLSX) с показаниями."""

    __tablename__ = "import_batches"
    __table_args__ = (Index("idx_import_batches_status", "status", "created_at"),)

    id: int | None = Field(default=None, primary_key=True)
    file_name: str = Field(max_length=255)
    file_path: str | None = Field(default=None, max_length=500)
    file_format: str = Field(max_length=20)
    total_rows: int = 0
    success_rows: int = 0
    error_rows: int = 0
    status: ImportStatus = Field(
        default=ImportStatus.PENDING,
        sa_type=enum_type(ImportStatus, "importstatus"),
    )
    error_message: str | None = None
    imported_by: int | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = timestamp_field()


class Reading(TimestampMixin, table=True):
    """Ежемесячные показания счётчиков и расход за 12 месяцев."""

    __tablename__ = "readings"
    __table_args__ = (
        CheckConstraint("month BETWEEN 1 AND 12"),
        CheckConstraint("consumption >= 0"),
        CheckConstraint("night_share_pct BETWEEN 0 AND 100"),
        UniqueConstraint(
            "ops_index",
            "meter_id",
            "resource_type",
            "year",
            "month",
            name="readings_unique_period",
            postgresql_nulls_not_distinct=True,
        ),
        Index("idx_readings_ops_period", "ops_index", "year", "month"),
        Index("idx_readings_resource", "resource_type", "year", "month"),
        Index("idx_readings_analytics", "ops_index", "resource_type", "year", "month"),
        Index("idx_readings_import", "import_batch_id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    meter_id: int | None = Field(default=None, foreign_key="meters.id")
    resource_type: ResourceType = Field(
        sa_type=enum_type(ResourceType, "resourcetype"),
    )
    year: int
    month: int = Field(ge=1, le=12)
    data_source: str | None = Field(default=None, max_length=50)
    import_batch_id: int | None = Field(default=None, foreign_key="import_batches.id")
    previous_reading: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=3
    )
    purchase_amount: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=3
    )
    current_reading: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=3
    )
    consumption: Decimal = Field(max_digits=15, decimal_places=3, ge=0)
    night_share_pct: Decimal | None = Field(
        default=None, max_digits=5, decimal_places=2
    )
    indoor_temp_c: Decimal | None = Field(default=None, max_digits=4, decimal_places=2)
    entered_by: int | None = None
    verified_by: int | None = None
    verified_at: datetime | None = None


class ReadingCharge(SQLModel, table=True):
    """Детализация начислений по зонам с SNAPSHOT ставки.

    rate_rub и vat_pct фиксируются на момент расчёта — если тариф
    изменят задним числом, история не пересчитается.
    """

    __tablename__ = "reading_charges"
    __table_args__ = (
        CheckConstraint("volume >= 0"),
        CheckConstraint("rate_rub >= 0"),
        UniqueConstraint("reading_id", "zone", name="reading_charges_reading_zone_key"),
        Index("idx_charges_reading", "reading_id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    reading_id: int = Field(foreign_key="readings.id", ondelete="CASCADE")
    tariff_id: int | None = Field(default=None, foreign_key="tariffs.id")
    zone: TariffZone = Field(
        default=TariffZone.SINGLE,
        sa_type=enum_type(TariffZone, "tariffzone"),
    )
    volume: Decimal = Field(max_digits=15, decimal_places=3, ge=0)
    rate_rub: Decimal = Field(max_digits=10, decimal_places=4, ge=0)
    unit_code: str = Field(default="kwh", max_length=10)
    vat_pct: Decimal = Field(default=Decimal("20.00"), max_digits=4, decimal_places=2)
    amount_rub: Decimal | None = Field(
        default=None,
        sa_column=Column(Numeric(20, 2), Computed("round(volume * rate_rub, 2)", persisted=True)),
    )
    vat_rub: Decimal | None = Field(
        default=None,
        sa_column=Column(
            Numeric(20, 2),
            Computed("round(volume * rate_rub * vat_pct * 0.01, 2)", persisted=True),
        ),
    )
    calculation_warning: str | None = None
    created_at: datetime | None = timestamp_field()
