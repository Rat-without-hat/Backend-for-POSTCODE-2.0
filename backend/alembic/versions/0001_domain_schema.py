"""Начальная схема паспортов, справочников, показаний и начислений."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_importstatus = postgresql.ENUM(
    "pending",
    "processing",
    "completed",
    "failed",
    name="importstatus",
    create_type=False,
)
_userrole = postgresql.ENUM(
    "ops_employee",
    "ops_manager",
    "maintenance_service",
    "regional_manager",
    "admin",
    name="userrole",
    create_type=False,
)
_auditaction = postgresql.ENUM(
    "INSERT", "UPDATE", "DELETE", name="auditaction", create_type=False
)
_fieldtype = postgresql.ENUM(
    "string", "number", "date", "boolean", "select", name="fieldtype", create_type=False
)
_resourcetype = postgresql.ENUM(
    "electricity",
    "heat",
    "water_cold",
    "water_hot",
    "water_drain",
    "gas_network",
    "gas_balloon",
    "coal",
    "diesel",
    "wood",
    "waste_solid",
    "waste_liquid",
    name="resourcetype",
    create_type=False,
)
_energyclass = postgresql.ENUM(
    "A++",
    "A+",
    "A",
    "B",
    "C",
    "D",
    "E",
    "F",
    "G",
    name="energyclass",
    create_type=False,
)
_suppliertype = postgresql.ENUM(
    "resource_supplier", "contractor", name="suppliertype", create_type=False
)
_recommendationstatus = postgresql.ENUM(
    "new",
    "in_progress",
    "completed",
    "rejected",
    name="recommendationstatus",
    create_type=False,
)
_billstatus = postgresql.ENUM(
    "paid", "pending_review", "discrepancy", name="billstatus", create_type=False
)
_meterstatus = postgresql.ENUM(
    "active", "verification_overdue", "absent", name="meterstatus", create_type=False
)
_notificationtype = postgresql.ENUM(
    "verification_overdue",
    "anomaly_detected",
    "job_due",
    "bill_discrepancy",
    "new_recommendation",
    "tariff_changed",
    "import_failed",
    "contract_expiring",
    name="notificationtype",
    create_type=False,
)
_tariffzone = postgresql.ENUM(
    "single", "t1", "t2", "peak", "semipeak", name="tariffzone", create_type=False
)
_contractstatus = postgresql.ENUM(
    "active", "suspended", "terminated", name="contractstatus", create_type=False
)
_recurrence = postgresql.ENUM(
    "daily",
    "weekly",
    "monthly",
    "quarterly",
    "yearly",
    name="recurrence",
    create_type=False,
)
_anomalytype = postgresql.ENUM(
    "consumption_spike",
    "consumption_drop",
    "temperature_violation",
    "overconsumption",
    "meter_malfunction",
    "night_day_swap",
    name="anomalytype",
    create_type=False,
)
_jobstatus = postgresql.ENUM(
    "planned",
    "in_progress",
    "completed",
    "cancelled",
    name="jobstatus",
    create_type=False,
)
_ENUMS = (
    _importstatus,
    _userrole,
    _auditaction,
    _fieldtype,
    _resourcetype,
    _energyclass,
    _suppliertype,
    _recommendationstatus,
    _billstatus,
    _meterstatus,
    _notificationtype,
    _tariffzone,
    _contractstatus,
    _recurrence,
    _anomalytype,
    _jobstatus,
)


def upgrade() -> None:
    # Несколько таблиц используют один физический тип PostgreSQL.
    for enum_type in _ENUMS:
        enum_type.create(op.get_bind(), checkfirst=False)

    op.create_table(
        "attachments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.String(length=100), nullable=False),
        sa.Column("file_type", sa.String(length=20), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("mime_type", sa.String(length=100), nullable=True),
        sa.Column("uploaded_by", sa.Integer(), nullable=True),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("description", sa.String(length=None), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_attachments_entity",
        "attachments",
        ["entity_type", "entity_id"],
        unique=False,
    )
    op.create_table(
        "dictionaries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=None), nullable=True),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "external_ids",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.String(length=100), nullable=False),
        sa.Column("external_system", sa.String(length=50), nullable=False),
        sa.Column("external_id", sa.String(length=255), nullable=False),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_external_ids_entity",
        "external_ids",
        ["entity_type", "entity_id"],
        unique=False,
    )
    op.create_table(
        "import_batches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=True),
        sa.Column("file_format", sa.String(length=20), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("success_rows", sa.Integer(), nullable=False),
        sa.Column("error_rows", sa.Integer(), nullable=False),
        sa.Column("status", _importstatus, nullable=False),
        sa.Column("error_message", sa.String(length=None), nullable=True),
        sa.Column("imported_by", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_import_batches_status",
        "import_batches",
        ["status", "created_at"],
        unique=False,
    )
    op.create_table(
        "regions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("climate_zone", sa.String(length=50), nullable=True),
        sa.Column("timezone", sa.String(length=50), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "units",
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("dimension", sa.String(length=20), nullable=False),
        sa.Column("to_base_factor", sa.Numeric(precision=15, scale=6), nullable=False),
        sa.Column("base_unit", sa.String(length=10), nullable=True),
        sa.PrimaryKeyConstraint("code"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("role", _userrole, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_login", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "api_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("scope", sa.String(length=50), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "idx_api_tokens_active",
        "api_tokens",
        ["is_active"],
        unique=False,
        postgresql_where=sa.text("is_active = TRUE"),
    )
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("username", sa.String(length=100), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.String(length=100), nullable=False),
        sa.Column("action", _auditaction, nullable=False),
        sa.Column("old_values", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_values", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("changed_fields", sa.ARRAY(sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("action IN ('INSERT', 'UPDATE', 'DELETE')"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_audit_action", "audit_log", ["action", "created_at"], unique=False
    )
    op.create_index(
        "idx_audit_changed_fields",
        "audit_log",
        ["changed_fields"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "idx_audit_entity",
        "audit_log",
        ["entity_type", "entity_id", "created_at"],
        unique=False,
    )
    op.create_index("idx_audit_time", "audit_log", ["created_at"], unique=False)
    op.create_index(
        "idx_audit_user", "audit_log", ["user_id", "created_at"], unique=False
    )
    op.create_table(
        "custom_field_definitions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("field_name", sa.String(length=100), nullable=False),
        sa.Column("field_label", sa.String(length=255), nullable=False),
        sa.Column("field_type", _fieldtype, nullable=False),
        sa.Column("dictionary_id", sa.Integer(), nullable=True),
        sa.Column("is_required", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("default_value", sa.String(length=None), nullable=True),
        sa.Column(
            "options",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=True,
        ),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "field_type <> 'select' OR dictionary_id IS NOT NULL "
            "OR COALESCE(jsonb_typeof(options) = 'object' AND options <> '{}'::jsonb, FALSE)"
        ),
        sa.CheckConstraint(
            "field_type IN ('string', 'number', 'date', 'boolean', 'select')"
        ),
        sa.ForeignKeyConstraint(
            ["dictionary_id"],
            ["dictionaries.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entity_type", "field_name"),
    )
    op.create_table(
        "dictionary_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dictionary_id", sa.Integer(), nullable=False),
        sa.Column("value", sa.String(length=255), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["dictionary_id"], ["dictionaries.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dictionary_id", "value"),
    )
    op.create_table(
        "norms",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("region_id", sa.Integer(), nullable=True),
        sa.Column("norm_type", sa.String(length=50), nullable=False),
        sa.Column("resource_type", _resourcetype, nullable=True),
        sa.Column("building_type", sa.String(length=50), nullable=True),
        sa.Column("value", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("unit_code", sa.String(length=10), nullable=True),
        sa.Column("document_ref", sa.String(length=255), nullable=True),
        sa.Column("description", sa.String(length=None), nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["region_id"],
            ["regions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "ops_passports",
        sa.Column("is_archived", sa.Boolean(), nullable=False),
        sa.Column("archived_at", sa.DateTime(), nullable=True),
        sa.Column("archived_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ops_index", sa.String(length=6), nullable=False),
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.Column("settlement", sa.String(length=255), nullable=False),
        sa.Column("address", sa.String(length=None), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("timezone", sa.String(length=50), nullable=False),
        sa.Column("building_type", sa.String(length=50), nullable=True),
        sa.Column("ownership_type", sa.String(length=50), nullable=True),
        sa.Column("energy_class", _energyclass, nullable=True),
        sa.Column("floors", sa.Integer(), nullable=True),
        sa.Column("total_area_m2", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("heated_area_m2", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column(
            "warehouse_share_pct", sa.Numeric(precision=5, scale=2), nullable=True
        ),
        sa.Column("construction_year", sa.Integer(), nullable=True),
        sa.Column("renovation_year", sa.Integer(), nullable=True),
        sa.Column("wall_material", sa.String(length=50), nullable=True),
        sa.Column(
            "heat_loss_coefficient", sa.Numeric(precision=5, scale=3), nullable=True
        ),
        sa.Column("window_type", sa.String(length=50), nullable=True),
        sa.Column("heating_type", sa.String(length=50), nullable=True),
        sa.Column("has_night_thermostat", sa.Boolean(), nullable=False),
        sa.Column("hot_water_type", sa.String(length=50), nullable=True),
        sa.Column("lighting_type", sa.String(length=50), nullable=True),
        sa.Column("has_vestibule", sa.Boolean(), nullable=False),
        sa.Column("door_closer_condition", sa.String(length=20), nullable=True),
        sa.Column("thermal_curtain_type", sa.String(length=50), nullable=True),
        sa.Column(
            "work_schedule",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=True,
        ),
        sa.Column("staff_count", sa.Integer(), nullable=True),
        sa.Column(
            "custom_attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=True,
        ),
        sa.Column("photo_path", sa.String(length=500), nullable=True),
        sa.CheckConstraint("ops_index ~ '^\\d{6}$'"),
        sa.CheckConstraint(
            "construction_year BETWEEN 1800 AND EXTRACT(YEAR FROM CURRENT_DATE)"
        ),
        sa.CheckConstraint("floors > 0"),
        sa.CheckConstraint("heated_area_m2 > 0"),
        sa.CheckConstraint("heated_area_m2 IS NULL OR heated_area_m2 <= total_area_m2"),
        sa.CheckConstraint(
            "renovation_year IS NULL OR construction_year IS NULL OR renovation_year >= construction_year"
        ),
        sa.CheckConstraint("staff_count >= 0"),
        sa.CheckConstraint("total_area_m2 > 0"),
        sa.CheckConstraint("warehouse_share_pct BETWEEN 0 AND 100"),
        sa.ForeignKeyConstraint(
            ["region_id"],
            ["regions.id"],
        ),
        sa.PrimaryKeyConstraint("ops_index"),
    )
    op.create_index(
        "idx_ops_active",
        "ops_passports",
        ["ops_index"],
        unique=False,
        postgresql_where=sa.text("NOT is_archived"),
    )
    op.create_index(
        "idx_ops_address_search",
        "ops_passports",
        [sa.text("to_tsvector('russian'::regconfig, address)")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "idx_ops_coords",
        "ops_passports",
        ["latitude", "longitude"],
        unique=False,
        postgresql_where=sa.text("latitude IS NOT NULL AND longitude IS NOT NULL"),
    )
    op.create_index(
        "idx_ops_custom_attrs",
        "ops_passports",
        ["custom_attributes"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index("idx_ops_region", "ops_passports", ["region_id"], unique=False)
    op.create_table(
        "regions_climate",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("avg_temp_c", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("humidity_pct", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("daylight_hours", sa.Numeric(precision=4, scale=2), nullable=True),
        sa.Column("heating_days", sa.Integer(), nullable=True),
        sa.CheckConstraint("daylight_hours BETWEEN 0 AND 24"),
        sa.CheckConstraint("heating_days >= 0"),
        sa.CheckConstraint("humidity_pct BETWEEN 0 AND 100"),
        sa.CheckConstraint("month BETWEEN 1 AND 12"),
        sa.ForeignKeyConstraint(["region_id"], ["regions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("region_id", "year", "month"),
    )
    op.create_table(
        "scenarios",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=None), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "parameters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=True,
        ),
        sa.Column(
            "results",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_scenarios_active",
        "scenarios",
        ["is_active"],
        unique=False,
        postgresql_where=sa.text("is_active = TRUE"),
    )
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("inn", sa.String(length=12), nullable=True),
        sa.Column("supplier_type", _suppliertype, nullable=False),
        sa.Column(
            "contacts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("inn ~ '^\\d{10}$|^\\d{12}$'"),
        sa.ForeignKeyConstraint(
            ["region_id"],
            ["regions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("inn"),
    )
    op.create_index("idx_suppliers_region", "suppliers", ["region_id"], unique=False)
    op.create_table(
        "user_regions",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("user_id IS NOT NULL"),
        sa.ForeignKeyConstraint(["region_id"], ["regions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "region_id"),
    )
    op.create_index("idx_user_regions_user", "user_regions", ["user_id"], unique=False)
    op.create_table(
        "ai_recommendations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("recommendation_type", sa.String(length=100), nullable=False),
        sa.Column("issue_description", sa.String(length=None), nullable=False),
        sa.Column("action_description", sa.String(length=None), nullable=False),
        sa.Column("legal_reference", sa.String(length=255), nullable=True),
        sa.Column("capex_rub", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("opex_savings_rub", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("payback_months", sa.Integer(), nullable=True),
        sa.Column(
            "calculation",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=True,
        ),
        sa.Column("confidence", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("model_name", sa.String(length=100), nullable=True),
        sa.Column("status", _recommendationstatus, nullable=False),
        sa.Column("decided_by_user_id", sa.Integer(), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("rejection_reason", sa.String(length=None), nullable=True),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("confidence BETWEEN 0 AND 100"),
        sa.CheckConstraint("payback_months IS NULL OR payback_months >= 0"),
        sa.ForeignKeyConstraint(
            ["decided_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_recommendations_decided",
        "ai_recommendations",
        ["decided_by_user_id", "decided_at"],
        unique=False,
    )
    op.create_index(
        "idx_recommendations_ops", "ai_recommendations", ["ops_index"], unique=False
    )
    op.create_index(
        "idx_recommendations_status", "ai_recommendations", ["status"], unique=False
    )
    op.create_table(
        "bills",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=True),
        sa.Column("resource_type", _resourcetype, nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("bill_number", sa.String(length=100), nullable=True),
        sa.Column(
            "calculated_amount", sa.Numeric(precision=12, scale=2), nullable=True
        ),
        sa.Column("invoice_amount", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("vat_amount", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("ocr_confidence", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("status", _billstatus, nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("paid_at", sa.DateTime(), nullable=True),
        sa.Column("penalty_applied", sa.Boolean(), nullable=False),
        sa.Column(
            "penalty_coefficient", sa.Numeric(precision=4, scale=2), nullable=False
        ),
        sa.Column("penalty_amount", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("file_path", sa.String(length=500), nullable=True),
        sa.Column("notes", sa.String(length=None), nullable=True),
        sa.CheckConstraint("month BETWEEN 1 AND 12"),
        sa.CheckConstraint("ocr_confidence BETWEEN 0 AND 100"),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "ops_index",
            "resource_type",
            "year",
            "month",
            "bill_number",
            name="bills_ops_resource_period_number_key",
        ),
    )
    op.create_index(
        "idx_bills_due",
        "bills",
        ["due_date"],
        unique=False,
        postgresql_where=sa.text("status <> 'paid'"),
    )
    op.create_index(
        "idx_bills_ops_period", "bills", ["ops_index", "year", "month"], unique=False
    )
    op.create_index("idx_bills_status", "bills", ["status"], unique=False)
    op.create_table(
        "equipment",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("equipment_type", sa.String(length=50), nullable=False),
        sa.Column("model", sa.String(length=255), nullable=True),
        sa.Column("nominal_power_w", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("avg_daily_hours", sa.Numeric(precision=4, scale=2), nullable=True),
        sa.Column("installation_date", sa.Date(), nullable=True),
        sa.Column("condition", sa.String(length=50), nullable=True),
        sa.Column(
            "custom_attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=True,
        ),
        sa.CheckConstraint(
            "avg_daily_hours IS NULL OR avg_daily_hours BETWEEN 0 AND 24"
        ),
        sa.CheckConstraint("nominal_power_w IS NULL OR nominal_power_w > 0"),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_equipment_ops", "equipment", ["ops_index"], unique=False)
    op.create_table(
        "meters",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=True),
        sa.Column("resource_type", _resourcetype, nullable=False),
        sa.Column("measurement_method", sa.String(length=50), nullable=False),
        sa.Column("serial_number", sa.String(length=100), nullable=True),
        sa.Column("tariff_zones", sa.Integer(), nullable=False),
        sa.Column("verification_date", sa.Date(), nullable=True),
        sa.Column("next_verification_date", sa.Date(), nullable=True),
        sa.Column("verification_interval_years", sa.Integer(), nullable=True),
        sa.Column(
            "transformation_ratio", sa.Numeric(precision=10, scale=4), nullable=False
        ),
        sa.Column("status", _meterstatus, nullable=False),
        sa.Column(
            "custom_attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=True,
        ),
        sa.CheckConstraint(
            "next_verification_date IS NULL OR verification_date IS NULL OR next_verification_date >= verification_date"
        ),
        sa.CheckConstraint("tariff_zones BETWEEN 1 AND 3"),
        sa.CheckConstraint(
            "verification_interval_years IS NULL OR verification_interval_years > 0"
        ),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_meters_ops", "meters", ["ops_index"], unique=False)
    op.create_index("idx_meters_supplier", "meters", ["supplier_id"], unique=False)
    op.create_index(
        "idx_meters_verification",
        "meters",
        ["next_verification_date"],
        unique=False,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("target_role", _userrole, nullable=True),
        sa.Column("ops_index", sa.String(length=None), nullable=True),
        sa.Column("type", _notificationtype, nullable=False),
        sa.Column("title", sa.String(length=None), nullable=False),
        sa.Column("message", sa.String(length=None), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("read_at", sa.DateTime(), nullable=True),
        sa.Column("related_entity_type", sa.String(length=50), nullable=True),
        sa.Column("related_entity_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("priority BETWEEN 1 AND 5"),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_notifications_ops", "notifications", ["ops_index", "is_read"], unique=False
    )
    op.create_index(
        "idx_notifications_type", "notifications", ["type", "created_at"], unique=False
    )
    op.create_index(
        "idx_notifications_unread",
        "notifications",
        ["user_id", "created_at"],
        unique=False,
        postgresql_where=sa.text("is_read = FALSE"),
    )
    op.create_index(
        "idx_notifications_user",
        "notifications",
        ["user_id", "is_read", "created_at"],
        unique=False,
    )
    op.create_table(
        "ops_resource_contracts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("resource_type", _resourcetype, nullable=False),
        sa.Column("price_category", sa.Integer(), nullable=True),
        sa.Column("tariff_plan", _tariffzone, nullable=False),
        sa.Column("contract_number", sa.String(length=100), nullable=True),
        sa.Column("contract_limit", sa.Numeric(precision=15, scale=3), nullable=True),
        sa.Column("status", _contractstatus, nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("assigned_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("price_category BETWEEN 1 AND 6"),
        sa.CheckConstraint("valid_to IS NULL OR valid_to >= valid_from"),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ops_index", "resource_type", "supplier_id", "valid_from"),
    )
    op.create_index(
        "idx_contracts_active",
        "ops_resource_contracts",
        ["ops_index", "resource_type"],
        unique=False,
        postgresql_where=sa.text("valid_to IS NULL AND status = 'active'"),
    )
    op.create_index(
        "idx_contracts_ops",
        "ops_resource_contracts",
        ["ops_index", "resource_type"],
        unique=False,
    )
    op.create_table(
        "ops_responsible_persons",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("role", sa.String(length=50), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_responsible_ops", "ops_responsible_persons", ["ops_index"], unique=False
    )
    op.create_table(
        "plans",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("resource_type", _resourcetype, nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column(
            "planned_consumption", sa.Numeric(precision=15, scale=3), nullable=True
        ),
        sa.Column(
            "planned_amount_rub", sa.Numeric(precision=14, scale=2), nullable=True
        ),
        sa.Column("approved_by", sa.Integer(), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.String(length=None), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("month BETWEEN 1 AND 12"),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ops_index", "resource_type", "year", "month"),
    )
    op.create_index(
        "idx_plans_ops_period", "plans", ["ops_index", "year", "month"], unique=False
    )
    op.create_table(
        "supplier_resources",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("resource_type", _resourcetype, nullable=False),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("supplier_id", "resource_type"),
    )
    op.create_index(
        "idx_supplier_resources_supplier",
        "supplier_resources",
        ["supplier_id"],
        unique=False,
    )
    op.create_table(
        "tariffs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("resource_type", _resourcetype, nullable=False),
        sa.Column("tariff_zone", _tariffzone, nullable=False),
        sa.Column("price_category", sa.Integer(), nullable=True),
        sa.Column("rate_rub", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("unit_code", sa.String(length=10), nullable=False),
        sa.Column("vat_pct", sa.Numeric(precision=4, scale=2), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("price_category BETWEEN 1 AND 6"),
        sa.CheckConstraint("rate_rub >= 0"),
        sa.CheckConstraint("valid_to IS NULL OR valid_to >= valid_from"),
        sa.ForeignKeyConstraint(
            ["region_id"],
            ["regions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_tariffs_active",
        "tariffs",
        ["region_id", "supplier_id", "resource_type", "tariff_zone", "price_category"],
        unique=False,
        postgresql_where=sa.text("valid_to IS NULL"),
    )
    op.create_index(
        "idx_tariffs_period", "tariffs", ["valid_from", "valid_to"], unique=False
    )
    op.create_table(
        "user_ops",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "ops_index"),
    )
    op.create_index("idx_user_ops_ops", "user_ops", ["ops_index"], unique=False)
    op.create_index("idx_user_ops_user", "user_ops", ["user_id"], unique=False)
    op.create_table(
        "visitor_traffic",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("visitors_count", sa.Integer(), nullable=False),
        sa.Column("operations_count", sa.Integer(), nullable=True),
        sa.CheckConstraint("month BETWEEN 1 AND 12"),
        sa.CheckConstraint("operations_count >= 0"),
        sa.CheckConstraint("visitors_count >= 0"),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ops_index", "year", "month"),
    )
    op.create_table(
        "maintenance_schedules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("job_category", sa.String(length=100), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=True),
        sa.Column("equipment_id", sa.Integer(), nullable=True),
        sa.Column("meter_id", sa.Integer(), nullable=True),
        sa.Column("recurrence", _recurrence, nullable=False),
        sa.Column("interval_value", sa.Integer(), nullable=False),
        sa.Column("planned_cost_rub", sa.Float(), nullable=True),
        sa.Column("next_run", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "recurrence IN ('daily', 'weekly', 'monthly', 'quarterly', 'yearly')"
        ),
        sa.ForeignKeyConstraint(
            ["equipment_id"],
            ["equipment.id"],
        ),
        sa.ForeignKeyConstraint(
            ["meter_id"],
            ["meters.id"],
        ),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_schedules_next_run",
        "maintenance_schedules",
        ["next_run"],
        unique=False,
        postgresql_where=sa.text("is_active"),
    )
    op.create_index(
        "idx_schedules_ops", "maintenance_schedules", ["ops_index"], unique=False
    )
    op.create_table(
        "readings",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("meter_id", sa.Integer(), nullable=True),
        sa.Column("resource_type", _resourcetype, nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("data_source", sa.String(length=50), nullable=True),
        sa.Column("import_batch_id", sa.Integer(), nullable=True),
        sa.Column("previous_reading", sa.Numeric(precision=15, scale=3), nullable=True),
        sa.Column("purchase_amount", sa.Numeric(precision=15, scale=3), nullable=True),
        sa.Column("current_reading", sa.Numeric(precision=15, scale=3), nullable=True),
        sa.Column("consumption", sa.Numeric(precision=15, scale=3), nullable=False),
        sa.Column("night_share_pct", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("indoor_temp_c", sa.Numeric(precision=4, scale=2), nullable=True),
        sa.Column("entered_by", sa.Integer(), nullable=True),
        sa.Column("verified_by", sa.Integer(), nullable=True),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("consumption >= 0"),
        sa.CheckConstraint("month BETWEEN 1 AND 12"),
        sa.CheckConstraint("night_share_pct BETWEEN 0 AND 100"),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["import_batches.id"],
        ),
        sa.ForeignKeyConstraint(
            ["meter_id"],
            ["meters.id"],
        ),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "ops_index",
            "meter_id",
            "resource_type",
            "year",
            "month",
            name="readings_unique_period",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        "idx_readings_analytics",
        "readings",
        ["ops_index", "resource_type", "year", "month"],
        unique=False,
    )
    op.create_index(
        "idx_readings_import", "readings", ["import_batch_id"], unique=False
    )
    op.create_index(
        "idx_readings_ops_period",
        "readings",
        ["ops_index", "year", "month"],
        unique=False,
    )
    op.create_index(
        "idx_readings_resource",
        "readings",
        ["resource_type", "year", "month"],
        unique=False,
    )
    op.create_table(
        "anomalies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("reading_id", sa.Integer(), nullable=True),
        sa.Column("anomaly_type", _anomalytype, nullable=False),
        sa.Column("metric_name", sa.String(length=100), nullable=False),
        sa.Column("baseline_value", sa.Numeric(precision=15, scale=3), nullable=True),
        sa.Column("actual_value", sa.Numeric(precision=15, scale=3), nullable=True),
        sa.Column("deviation_pct", sa.Numeric(precision=7, scale=2), nullable=True),
        sa.Column("deviation_sigma", sa.Numeric(precision=7, scale=2), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("severity", sa.Integer(), nullable=True),
        sa.Column("description", sa.String(length=None), nullable=True),
        sa.Column(
            "detected_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("resolved_by", sa.Integer(), nullable=True),
        sa.Column("resolution", sa.String(length=None), nullable=True),
        sa.Column("is_confirmed", sa.Boolean(), nullable=False),
        sa.CheckConstraint("severity BETWEEN 1 AND 5"),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["reading_id"],
            ["readings.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_anomalies_ops", "anomalies", ["ops_index", "detected_at"], unique=False
    )
    op.create_index(
        "idx_anomalies_type", "anomalies", ["anomaly_type", "detected_at"], unique=False
    )
    op.create_index(
        "idx_anomalies_unresolved",
        "anomalies",
        ["ops_index"],
        unique=False,
        postgresql_where=sa.text("resolved_at IS NULL"),
    )
    op.create_table(
        "maintenance_jobs",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ops_index", sa.String(length=None), nullable=False),
        sa.Column("schedule_id", sa.Integer(), nullable=True),
        sa.Column("supplier_id", sa.Integer(), nullable=True),
        sa.Column("equipment_id", sa.Integer(), nullable=True),
        sa.Column("meter_id", sa.Integer(), nullable=True),
        sa.Column("job_category", sa.String(length=100), nullable=False),
        sa.Column("planned_date", sa.Date(), nullable=True),
        sa.Column("actual_date", sa.Date(), nullable=True),
        sa.Column("planned_cost_rub", sa.Float(), nullable=True),
        sa.Column("cost_rub", sa.Float(), nullable=True),
        sa.Column("status", _jobstatus, nullable=False),
        sa.Column("completed_by", sa.Integer(), nullable=True),
        sa.Column("notes", sa.String(length=None), nullable=True),
        sa.CheckConstraint("cost_rub IS NULL OR cost_rub >= 0"),
        sa.ForeignKeyConstraint(
            ["equipment_id"],
            ["equipment.id"],
        ),
        sa.ForeignKeyConstraint(
            ["meter_id"],
            ["meters.id"],
        ),
        sa.ForeignKeyConstraint(
            ["ops_index"], ["ops_passports.ops_index"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["schedule_id"],
            ["maintenance_schedules.id"],
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_maintenance_equipment", "maintenance_jobs", ["equipment_id"], unique=False
    )
    op.create_index(
        "idx_maintenance_meter", "maintenance_jobs", ["meter_id"], unique=False
    )
    op.create_index(
        "idx_maintenance_ops", "maintenance_jobs", ["ops_index"], unique=False
    )
    op.create_index(
        "idx_maintenance_planned",
        "maintenance_jobs",
        ["planned_date", "status"],
        unique=False,
    )
    op.create_index(
        "idx_maintenance_schedule", "maintenance_jobs", ["schedule_id"], unique=False
    )
    op.create_table(
        "reading_charges",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("reading_id", sa.Integer(), nullable=False),
        sa.Column("tariff_id", sa.Integer(), nullable=True),
        sa.Column("zone", _tariffzone, nullable=False),
        sa.Column("volume", sa.Numeric(precision=15, scale=3), nullable=False),
        sa.Column("rate_rub", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("unit_code", sa.String(length=10), nullable=False),
        sa.Column("vat_pct", sa.Numeric(precision=4, scale=2), nullable=False),
        sa.Column(
            "amount_rub",
            sa.Numeric(precision=20, scale=2),
            sa.Computed("round(volume * rate_rub, 2)", persisted=True),
            nullable=True,
        ),
        sa.Column(
            "vat_rub",
            sa.Numeric(precision=20, scale=2),
            sa.Computed("round(volume * rate_rub * vat_pct * 0.01, 2)", persisted=True),
            nullable=True,
        ),
        sa.Column("calculation_warning", sa.String(length=None), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("rate_rub >= 0"),
        sa.CheckConstraint("volume >= 0"),
        sa.ForeignKeyConstraint(["reading_id"], ["readings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tariff_id"],
            ["tariffs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "reading_id", "zone", name="reading_charges_reading_zone_key"
        ),
    )
    op.create_index(
        "idx_charges_reading", "reading_charges", ["reading_id"], unique=False
    )


def downgrade() -> None:
    op.drop_table("reading_charges")
    op.drop_table("maintenance_jobs")
    op.drop_table("anomalies")
    op.drop_table("readings")
    op.drop_table("maintenance_schedules")
    op.drop_table("visitor_traffic")
    op.drop_table("user_ops")
    op.drop_table("tariffs")
    op.drop_table("supplier_resources")
    op.drop_table("plans")
    op.drop_table("ops_responsible_persons")
    op.drop_table("ops_resource_contracts")
    op.drop_table("notifications")
    op.drop_table("meters")
    op.drop_table("equipment")
    op.drop_table("bills")
    op.drop_table("ai_recommendations")
    op.drop_table("user_regions")
    op.drop_table("suppliers")
    op.drop_table("scenarios")
    op.drop_table("regions_climate")
    op.drop_table("ops_passports")
    op.drop_table("norms")
    op.drop_table("dictionary_items")
    op.drop_table("custom_field_definitions")
    op.drop_table("audit_log")
    op.drop_table("api_tokens")
    op.drop_table("users")
    op.drop_table("units")
    op.drop_table("regions")
    op.drop_table("import_batches")
    op.drop_table("external_ids")
    op.drop_table("dictionaries")
    op.drop_table("attachments")
    for enum_type in reversed(_ENUMS):
        enum_type.drop(op.get_bind(), checkfirst=False)
