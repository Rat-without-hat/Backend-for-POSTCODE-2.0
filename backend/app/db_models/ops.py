"""Объекты: паспорта ОПС, договоры, ответственные, оборудование, счётчики, вложения."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Column, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .base import SoftDeleteMixin, TimestampMixin, enum_type, timestamp_field
from .enums import ContractStatus, EnergyClass, MeterStatus, ResourceType, TariffZone


class OpsPassport(TimestampMixin, SoftDeleteMixin, table=True):
    """Карточка отделения почтовой связи."""

    __tablename__ = "ops_passports"
    __table_args__ = (
        CheckConstraint(r"ops_index ~ '^\d{6}$'"),
        CheckConstraint("total_area_m2 > 0"),
        CheckConstraint("heated_area_m2 > 0"),
        CheckConstraint("warehouse_share_pct BETWEEN 0 AND 100"),
        CheckConstraint(
            "construction_year BETWEEN 1800 AND EXTRACT(YEAR FROM CURRENT_DATE)"
        ),
        CheckConstraint("heated_area_m2 IS NULL OR heated_area_m2 <= total_area_m2"),
        CheckConstraint(
            "renovation_year IS NULL OR construction_year IS NULL "
            "OR renovation_year >= construction_year"
        ),
        CheckConstraint("floors > 0"),
        CheckConstraint("staff_count >= 0"),
        Index("idx_ops_region", "region_id"),
        Index("idx_ops_custom_attrs", "custom_attributes", postgresql_using="gin"),
        Index(
            "idx_ops_address_search",
            text("to_tsvector('russian'::regconfig, address)"),
            postgresql_using="gin",
        ),
        Index("idx_ops_active", "ops_index", postgresql_where=text("NOT is_archived")),
        Index(
            "idx_ops_coords",
            "latitude",
            "longitude",
            postgresql_where=text("latitude IS NOT NULL AND longitude IS NOT NULL"),
        ),
    )

    ops_index: str = Field(primary_key=True, max_length=6)
    region_id: int = Field(foreign_key="regions.id")
    settlement: str = Field(max_length=255)
    address: str
    latitude: Decimal | None = Field(default=None, max_digits=9, decimal_places=6)
    longitude: Decimal | None = Field(default=None, max_digits=9, decimal_places=6)
    timezone: str = Field(default="Europe/Moscow", max_length=50)
    building_type: str | None = Field(default=None, max_length=50)
    ownership_type: str | None = Field(default=None, max_length=50)
    energy_class: EnergyClass | None = Field(
        default=None,
        sa_type=enum_type(EnergyClass, "energyclass"),
    )
    floors: int | None = Field(default=None, gt=0)
    total_area_m2: Decimal = Field(max_digits=10, decimal_places=2, gt=0)
    heated_area_m2: Decimal | None = Field(
        default=None, max_digits=10, decimal_places=2
    )
    warehouse_share_pct: Decimal | None = Field(
        default=None, max_digits=5, decimal_places=2
    )
    construction_year: int | None = None
    renovation_year: int | None = None
    wall_material: str | None = Field(default=None, max_length=50)
    heat_loss_coefficient: Decimal | None = Field(
        default=None, max_digits=5, decimal_places=3
    )
    window_type: str | None = Field(default=None, max_length=50)
    heating_type: str | None = Field(default=None, max_length=50)
    has_night_thermostat: bool = False
    hot_water_type: str | None = Field(default=None, max_length=50)
    lighting_type: str | None = Field(default=None, max_length=50)
    has_vestibule: bool = False
    door_closer_condition: str | None = Field(default=None, max_length=20)
    thermal_curtain_type: str | None = Field(default=None, max_length=50)
    work_schedule: dict = Field(
        default_factory=dict, sa_column=Column(JSONB, server_default="{}")
    )
    staff_count: int | None = Field(default=None, ge=0)
    custom_attributes: dict = Field(
        default_factory=dict, sa_column=Column(JSONB, server_default="{}")
    )
    photo_path: str | None = Field(default=None, max_length=500)


class OpsResponsiblePerson(SQLModel, table=True):
    """Ответственные лица при ОПС."""

    __tablename__ = "ops_responsible_persons"
    __table_args__ = (Index("idx_responsible_ops", "ops_index"),)

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="CASCADE")
    user_id: int | None = Field(default=None)
    role: str = Field(max_length=50)
    full_name: str = Field(max_length=255)
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=255)
    is_primary: bool = False
    created_at: datetime | None = timestamp_field()


class OpsResourceContract(SQLModel, table=True):
    """Договор ОПС с поставщиком по конкретному ресурсу."""

    __tablename__ = "ops_resource_contracts"
    __table_args__ = (
        CheckConstraint("price_category BETWEEN 1 AND 6"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from"),
        UniqueConstraint("ops_index", "resource_type", "supplier_id", "valid_from"),
        Index("idx_contracts_ops", "ops_index", "resource_type"),
        Index(
            "idx_contracts_active",
            "ops_index",
            "resource_type",
            postgresql_where=text("valid_to IS NULL AND status = 'active'"),
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    supplier_id: int = Field(foreign_key="suppliers.id")
    resource_type: ResourceType = Field(
        sa_type=enum_type(ResourceType, "resourcetype"),
    )
    price_category: int | None = Field(default=None, ge=1, le=6)
    tariff_plan: TariffZone = Field(
        default=TariffZone.SINGLE,
        sa_type=enum_type(TariffZone, "tariffzone"),
    )
    contract_number: str | None = Field(default=None, max_length=100)
    contract_limit: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=3
    )
    status: ContractStatus = Field(
        default=ContractStatus.ACTIVE,
        sa_type=enum_type(ContractStatus, "contractstatus"),
    )
    valid_from: date
    valid_to: date | None = None
    assigned_by: int | None = None
    created_at: datetime | None = timestamp_field()


class Equipment(TimestampMixin, table=True):
    """Оборудование внутри ОПС (для расчёта экономии от замены)."""

    __tablename__ = "equipment"
    __table_args__ = (
        CheckConstraint("nominal_power_w IS NULL OR nominal_power_w > 0"),
        CheckConstraint("avg_daily_hours IS NULL OR avg_daily_hours BETWEEN 0 AND 24"),
        Index("idx_equipment_ops", "ops_index"),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    equipment_type: str = Field(max_length=50)
    model: str | None = Field(default=None, max_length=255)
    nominal_power_w: Decimal | None = Field(
        default=None, max_digits=10, decimal_places=2
    )
    avg_daily_hours: Decimal | None = Field(
        default=None, max_digits=4, decimal_places=2
    )
    installation_date: date | None = None
    condition: str | None = Field(default=None, max_length=50)
    custom_attributes: dict = Field(
        default_factory=dict, sa_column=Column(JSONB, server_default="{}")
    )


class Meter(TimestampMixin, table=True):
    """Приборы учёта и склады топлива."""

    __tablename__ = "meters"
    __table_args__ = (
        CheckConstraint("tariff_zones BETWEEN 1 AND 3"),
        CheckConstraint(
            "verification_interval_years IS NULL OR verification_interval_years > 0"
        ),
        CheckConstraint(
            "next_verification_date IS NULL OR verification_date IS NULL "
            "OR next_verification_date >= verification_date"
        ),
        Index("idx_meters_ops", "ops_index"),
        Index("idx_meters_supplier", "supplier_id"),
        Index(
            "idx_meters_verification",
            "next_verification_date",
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    supplier_id: int | None = Field(default=None, foreign_key="suppliers.id")
    resource_type: ResourceType = Field(
        sa_type=enum_type(ResourceType, "resourcetype"),
    )
    measurement_method: str = Field(max_length=50)
    serial_number: str | None = Field(default=None, max_length=100)
    tariff_zones: int = Field(default=1, ge=1, le=3)
    verification_date: date | None = None
    next_verification_date: date | None = None
    verification_interval_years: int | None = Field(default=None, gt=0)
    transformation_ratio: Decimal = Field(
        default=Decimal("1.0"), max_digits=10, decimal_places=4
    )
    status: MeterStatus = Field(
        default=MeterStatus.ACTIVE,
        sa_type=enum_type(MeterStatus, "meterstatus"),
    )
    custom_attributes: dict = Field(
        default_factory=dict, sa_column=Column(JSONB, server_default="{}")
    )


class Attachment(SQLModel, table=True):
    """Файлы (квитанции, фото, сканы) — только путь, не base64."""

    __tablename__ = "attachments"
    __table_args__ = (Index("idx_attachments_entity", "entity_type", "entity_id"),)

    id: int | None = Field(default=None, primary_key=True)
    entity_type: str = Field(max_length=50)
    entity_id: str = Field(max_length=100)
    file_type: str = Field(max_length=20)
    file_path: str = Field(max_length=500)
    file_name: str | None = Field(default=None, max_length=255)
    file_size_bytes: int | None = None
    mime_type: str | None = Field(default=None, max_length=100)
    uploaded_by: int | None = None
    uploaded_at: datetime | None = timestamp_field()
    description: str | None = None
