"""Типизированный снимок 17 таблиц аналитиков и месячная витрина показаний."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workspace_branches", sa.Column("region", sa.String()))
    op.alter_column(
        "workspace_branches", "area", existing_type=sa.Integer(), type_=sa.Numeric()
    )
    op.execute("CREATE SCHEMA analyst_2026")
    op.execute("""
        CREATE TABLE analyst_2026.ops_list (
            ops_index text PRIMARY KEY CHECK (ops_index ~ '^[0-9]{6}$'),
            region_id integer NOT NULL, region_name text NOT NULL, settlement text NOT NULL,
            locality_type text NOT NULL, address text NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.ops_passports (
            ops_index text PRIMARY KEY REFERENCES analyst_2026.ops_list,
            region_id integer NOT NULL, settlement text NOT NULL, locality_type text NOT NULL,
            address text NOT NULL, building_placement text NOT NULL, energy_efficiency_class text NOT NULL,
            total_area_m2 numeric NOT NULL CHECK (total_area_m2 > 0), wall_material text NOT NULL,
            window_type text NOT NULL, heating_type text NOT NULL, has_night_thermostat boolean NOT NULL,
            hot_water_type text NOT NULL, lighting_type text NOT NULL, has_vestibule boolean NOT NULL,
            door_closer_ok boolean NOT NULL, work_schedule text NOT NULL, staff_count integer NOT NULL,
            avg_indoor_temp_c numeric NOT NULL, custom_attributes jsonb NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.contractors (
            supplier_id text PRIMARY KEY, region_id integer NOT NULL, name text NOT NULL,
            inn text NOT NULL, role_type text NOT NULL, resource_or_service text NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.tariffs (
            tariff_id text PRIMARY KEY, region_id integer NOT NULL,
            supplier_id text NOT NULL REFERENCES analyst_2026.contractors,
            resource_type text NOT NULL, tariff_zone text NOT NULL, unit text NOT NULL,
            rate_rub numeric NOT NULL, valid_from date NOT NULL, valid_to date,
            CHECK (valid_to >= valid_from)
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.norms (
            norm_id text PRIMARY KEY, category text NOT NULL, parameter text NOT NULL,
            min_value numeric, max_value numeric, unit text NOT NULL, standard_ref text NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.regions_climate (
            region_id integer, year integer, month integer CHECK (month BETWEEN 1 AND 12),
            avg_temp_c numeric NOT NULL, humidity_pct numeric NOT NULL,
            daylight_hours numeric NOT NULL, heating_days integer NOT NULL, data_source text NOT NULL,
            PRIMARY KEY (region_id, year, month)
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.equipment (
            equipment_id text PRIMARY KEY, ops_index text NOT NULL REFERENCES analyst_2026.ops_passports,
            category text NOT NULL, model_name text NOT NULL, power_watts integer NOT NULL,
            quantity integer NOT NULL, daily_hours numeric NOT NULL, install_year integer NOT NULL,
            condition_status text NOT NULL, custom_attributes jsonb NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.meters (
            meter_id text PRIMARY KEY, ops_index text NOT NULL REFERENCES analyst_2026.ops_passports,
            supplier_id text NOT NULL REFERENCES analyst_2026.contractors,
            resource_type text NOT NULL, meter_model text NOT NULL, serial_number text NOT NULL,
            accounting_method text NOT NULL, tariff_zones_count integer NOT NULL,
            next_verification_date date, status text NOT NULL, custom_attributes jsonb NOT NULL,
            UNIQUE (meter_id, ops_index, resource_type)
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.readings (
            reading_id text PRIMARY KEY, meter_id text NOT NULL, ops_index text NOT NULL,
            resource_type text NOT NULL, tariff_zone text NOT NULL, year integer NOT NULL,
            month integer NOT NULL CHECK (month BETWEEN 1 AND 12), prev_value numeric NOT NULL,
            curr_value numeric NOT NULL, consumption numeric NOT NULL CHECK (consumption >= 0),
            unit text NOT NULL, tariff_id text NOT NULL REFERENCES analyst_2026.tariffs,
            applied_rate_rub numeric NOT NULL, penalty_multiplier numeric NOT NULL,
            calculated_cost_rub numeric NOT NULL CHECK (calculated_cost_rub >= 0),
            is_anomaly boolean NOT NULL,
            FOREIGN KEY (meter_id, ops_index, resource_type) REFERENCES analyst_2026.meters
                (meter_id, ops_index, resource_type)
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.bills_and_ocr (
            bill_id text PRIMARY KEY, ops_index text NOT NULL REFERENCES analyst_2026.ops_passports,
            resource_type text NOT NULL, year integer NOT NULL,
            month integer NOT NULL CHECK (month BETWEEN 1 AND 12), calculated_amount_rub numeric NOT NULL,
            ocr_recognized_amount_rub numeric NOT NULL, diff_rub numeric NOT NULL,
            ocr_confidence numeric NOT NULL CHECK (ocr_confidence BETWEEN 0 AND 1),
            status text NOT NULL, discrepancy_reason text, file_path text
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.visitor_traffic (
            ops_index text REFERENCES analyst_2026.ops_passports, year integer,
            month integer CHECK (month BETWEEN 1 AND 12), visitors_count integer NOT NULL,
            postal_operations_count integer NOT NULL,
            PRIMARY KEY (ops_index, year, month)
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.maintenance_jobs (
            job_id text PRIMARY KEY, ops_index text NOT NULL REFERENCES analyst_2026.ops_passports,
            contractor_id text NOT NULL REFERENCES analyst_2026.contractors,
            equipment_id text REFERENCES analyst_2026.equipment, meter_id text REFERENCES analyst_2026.meters,
            job_type text NOT NULL, description text NOT NULL, scheduled_date date NOT NULL,
            completed_date date, cost_rub numeric NOT NULL, status text NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.ai_recommendations (
            rec_id text PRIMARY KEY, ops_index text NOT NULL REFERENCES analyst_2026.ops_passports,
            category text NOT NULL, problem_reason text NOT NULL, recommended_action text NOT NULL,
            annual_saving_rub numeric NOT NULL, implementation_cost_rub numeric NOT NULL,
            payback_months numeric NOT NULL, status text NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.users (
            user_id text PRIMARY KEY, full_name text NOT NULL, email text UNIQUE NOT NULL,
            role text NOT NULL, region_id integer, ops_index text REFERENCES analyst_2026.ops_list
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.custom_field_definitions (
            field_id text PRIMARY KEY, target_table text NOT NULL, field_key text NOT NULL,
            field_label text NOT NULL, data_type text NOT NULL, is_required boolean NOT NULL,
            options_json jsonb NOT NULL, UNIQUE (target_table, field_key)
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.dictionaries (
            dict_id text PRIMARY KEY, dict_code text UNIQUE NOT NULL, dict_name text NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE analyst_2026.dictionary_items (
            item_id text PRIMARY KEY, dict_id text NOT NULL REFERENCES analyst_2026.dictionaries,
            item_code text NOT NULL, item_value text NOT NULL, sort_order integer NOT NULL,
            UNIQUE (dict_id, item_code)
        )
    """)
    op.execute(r"""
        CREATE VIEW analyst_2026.monthly_readings AS
        SELECT ops_index AS branch_id, year::text || '-' || lpad(month::text, 2, '0') AS period,
               resource, sum(consumption) AS quantity, sum(calculated_cost_rub) AS amount,
               bool_or(is_anomaly) AS flagged
        FROM analyst_2026.readings
        JOIN (VALUES
            ('Электроэнергия', 'кВт·ч', 'electricity'),
            ('ХВС', U&'\043C\00B3', 'water'),
            ('Тепловая энергия', 'Гкал', 'heat'),
            ('Газ сетевой', U&'\043C\00B3', 'gas'),
            ('Уголь', 'т', 'coal')
        ) AS mapping(resource_type, unit, resource) USING (resource_type, unit)
        GROUP BY ops_index, year, month, resource
    """)


def downgrade() -> None:
    op.execute("DROP VIEW analyst_2026.monthly_readings")
    for table in (
        "dictionary_items", "dictionaries", "custom_field_definitions", "users",
        "ai_recommendations", "maintenance_jobs", "visitor_traffic", "bills_and_ocr",
        "readings", "meters", "equipment", "regions_climate", "norms", "tariffs",
        "contractors", "ops_passports", "ops_list",
    ):
        op.drop_table(table, schema="analyst_2026")
    op.execute("DROP SCHEMA analyst_2026")
    op.drop_column("workspace_branches", "region")
    op.alter_column(
        "workspace_branches", "area", existing_type=sa.Numeric(), type_=sa.Integer()
    )
