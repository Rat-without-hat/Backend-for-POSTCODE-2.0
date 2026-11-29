"""Справочники: регионы, климат, поставщики, тарифы, нормативы, единицы."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Column, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .base import enum_type, timestamp_field
from .enums import ResourceType, SupplierType, TariffZone


class Region(SQLModel, table=True):
    __tablename__ = "regions"

    id: int | None = Field(default=None, primary_key=True)
    code: str = Field(max_length=10, unique=True)
    name: str = Field(max_length=255)
    climate_zone: str | None = Field(default=None, max_length=50)
    timezone: str = Field(default="Europe/Moscow", max_length=50)
    created_at: datetime | None = timestamp_field()


class RegionsClimate(SQLModel, table=True):
    """Фактические климатические данные по месяцам (пополняемые)."""

    __tablename__ = "regions_climate"
    __table_args__ = (
        UniqueConstraint("region_id", "year", "month"),
        CheckConstraint("month BETWEEN 1 AND 12"),
        CheckConstraint("humidity_pct BETWEEN 0 AND 100"),
        CheckConstraint("daylight_hours BETWEEN 0 AND 24"),
        CheckConstraint("heating_days >= 0"),
    )

    id: int | None = Field(default=None, primary_key=True)
    region_id: int = Field(foreign_key="regions.id", ondelete="CASCADE")
    year: int
    month: int
    avg_temp_c: Decimal | None = Field(default=None, max_digits=5, decimal_places=2)
    humidity_pct: Decimal | None = Field(default=None, max_digits=5, decimal_places=2)
    daylight_hours: Decimal | None = Field(default=None, max_digits=4, decimal_places=2)
    heating_days: int | None = None


class Supplier(SQLModel, table=True):
    """РСО и подрядчики ТОиР (одна таблица, тип через supplier_type)."""

    __tablename__ = "suppliers"
    __table_args__ = (
        CheckConstraint(r"inn ~ '^\d{10}$|^\d{12}$'"),
        Index("idx_suppliers_region", "region_id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    region_id: int = Field(foreign_key="regions.id")
    name: str = Field(max_length=255)
    inn: str | None = Field(default=None, max_length=12, unique=True)
    supplier_type: SupplierType = Field(
        sa_type=enum_type(SupplierType, "suppliertype"),
    )
    contacts: dict = Field(
        default_factory=dict, sa_column=Column(JSONB, server_default="{}")
    )
    is_active: bool = True
    created_at: datetime | None = timestamp_field()


class SupplierResource(SQLModel, table=True):
    """Какие ресурсы поставляет конкретный поставщик (M:N)."""

    __tablename__ = "supplier_resources"
    __table_args__ = (
        UniqueConstraint("supplier_id", "resource_type"),
        Index("idx_supplier_resources_supplier", "supplier_id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    supplier_id: int = Field(foreign_key="suppliers.id", ondelete="CASCADE")
    resource_type: ResourceType = Field(
        sa_type=enum_type(ResourceType, "resourcetype"),
    )


class Tariff(SQLModel, table=True):
    """Тарифы с историей (valid_from / valid_to)."""

    __tablename__ = "tariffs"
    __table_args__ = (
        CheckConstraint("price_category BETWEEN 1 AND 6"),
        CheckConstraint("rate_rub >= 0"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from"),
        Index(
            "idx_tariffs_active",
            "region_id",
            "supplier_id",
            "resource_type",
            "tariff_zone",
            "price_category",
            postgresql_where=text("valid_to IS NULL"),
        ),
        Index("idx_tariffs_period", "valid_from", "valid_to"),
    )

    id: int | None = Field(default=None, primary_key=True)
    region_id: int = Field(foreign_key="regions.id")
    supplier_id: int = Field(foreign_key="suppliers.id")
    resource_type: ResourceType = Field(
        sa_type=enum_type(ResourceType, "resourcetype"),
    )
    tariff_zone: TariffZone = Field(
        default=TariffZone.SINGLE,
        sa_type=enum_type(TariffZone, "tariffzone"),
    )
    price_category: int | None = Field(default=None, ge=1, le=6)
    rate_rub: Decimal = Field(max_digits=10, decimal_places=4, ge=0)
    unit_code: str = Field(default="kwh", max_length=10)
    vat_pct: Decimal = Field(default=Decimal("20.00"), max_digits=4, decimal_places=2)
    valid_from: date
    valid_to: date | None = None
    created_at: datetime | None = timestamp_field()


class Norm(SQLModel, table=True):
    """Нормативы по регионам и ГОСТам (базовая линия ИСО 50001)."""

    __tablename__ = "norms"

    id: int | None = Field(default=None, primary_key=True)
    region_id: int | None = Field(default=None, foreign_key="regions.id")
    norm_type: str = Field(max_length=50)
    resource_type: ResourceType | None = Field(
        default=None,
        sa_type=enum_type(ResourceType, "resourcetype"),
    )
    building_type: str | None = Field(default=None, max_length=50)
    value: Decimal = Field(max_digits=10, decimal_places=4)
    unit_code: str | None = Field(default=None, max_length=10)
    document_ref: str | None = Field(default=None, max_length=255)
    description: str | None = None
    valid_from: date | None = None
    valid_to: date | None = None


class Unit(SQLModel, table=True):
    """Единицы измерения с коэффициентом пересчёта в базовую."""

    __tablename__ = "units"

    code: str = Field(primary_key=True, max_length=10)
    name: str = Field(max_length=50)
    dimension: str = Field(max_length=20)
    to_base_factor: Decimal = Field(
        default=Decimal("1.0"), max_digits=15, decimal_places=6
    )
    base_unit: str | None = Field(default=None, max_length=10)
