"""Link the workspace catalog to the domain passports and backfill the loaded snapshot."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT id FROM workspace_revision WHERE id = 1 FOR UPDATE")
    op.add_column("workspace_branches", sa.Column("ops_index", sa.String(6)))
    op.create_unique_constraint(
        "workspace_branch_ops_index_key", "workspace_branches", ["ops_index"]
    )
    op.create_foreign_key(
        "workspace_branch_passport_fk",
        "workspace_branches",
        "ops_passports",
        ["ops_index"],
        ["ops_index"],
    )
    op.create_check_constraint(
        "workspace_branch_matching_index", "workspace_branches", "ops_index = postal_index"
    )
    op.execute("""
        CREATE FUNCTION analyst_2026.sync_catalog() RETURNS boolean
        LANGUAGE plpgsql AS $$
        DECLARE
            affected integer;
            changed boolean;
            unlinked_index text;
        BEGIN
            -- Region codes are source identifiers. Existing internal IDs stay stable.
            INSERT INTO regions (code, name, timezone)
            SELECT DISTINCT o.region_id::text, o.region_name, 'Europe/Moscow'
            FROM analyst_2026.ops_list o
            ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name
            WHERE regions.name IS DISTINCT FROM EXCLUDED.name;
            GET DIAGNOSTICS affected = ROW_COUNT;
            changed := affected > 0;

            -- Initialize missing passports without overwriting existing domain edits.
            INSERT INTO ops_passports (
                ops_index, region_id, settlement, address, timezone, building_type,
                energy_class, total_area_m2, wall_material, window_type, heating_type,
                has_night_thermostat, hot_water_type, lighting_type, has_vestibule,
                door_closer_condition, work_schedule, staff_count, custom_attributes,
                is_archived
            )
            SELECT o.ops_index, r.id, o.settlement, o.address, r.timezone,
                   p.building_placement, p.energy_efficiency_class::energyclass,
                   p.total_area_m2, p.wall_material, p.window_type, p.heating_type,
                   p.has_night_thermostat, p.hot_water_type, p.lighting_type, p.has_vestibule,
                   CASE WHEN p.door_closer_ok THEN 'working' ELSE 'broken' END,
                   jsonb_build_object('text', p.work_schedule), p.staff_count,
                   p.custom_attributes || jsonb_build_object('avg_indoor_temp_c', p.avg_indoor_temp_c),
                   false
            FROM analyst_2026.ops_list o
            JOIN analyst_2026.ops_passports p USING (ops_index)
            JOIN regions r ON r.code = o.region_id::text
            ON CONFLICT (ops_index) DO NOTHING;
            GET DIAGNOSTICS affected = ROW_COUNT;
            changed := changed OR affected > 0;

            -- Prefer an existing link, then the original catalog ID, then a sole match.
            INSERT INTO workspace_branches (
                id, ops_index, postal_index, city, address, area, hours, format, assigned, region
            )
            SELECT COALESCE(existing.linked_id, existing.catalog_id,
                            existing.single_id, o.ops_index),
                   o.ops_index, o.ops_index, o.settlement, o.address, p.total_area_m2,
                   p.work_schedule, o.locality_type,
                   EXISTS (SELECT 1 FROM analyst_2026.users u WHERE u.ops_index = o.ops_index),
                   o.region_name
            FROM analyst_2026.ops_list o
            JOIN analyst_2026.ops_passports p USING (ops_index)
            CROSS JOIN LATERAL (
                SELECT max(id) FILTER (WHERE b.ops_index = o.ops_index) AS linked_id,
                       max(id) FILTER (WHERE b.id = o.ops_index) AS catalog_id,
                       min(id) AS single_id,
                       count(*) AS matches
                FROM workspace_branches b
                WHERE b.ops_index = o.ops_index
                   OR (b.ops_index IS NULL AND b.postal_index = o.ops_index)
            ) existing
            WHERE existing.linked_id IS NOT NULL OR existing.catalog_id IS NOT NULL
               OR existing.matches <= 1
            ON CONFLICT (id) DO UPDATE SET
                ops_index = EXCLUDED.ops_index, city = EXCLUDED.city, address = EXCLUDED.address,
                area = EXCLUDED.area, hours = EXCLUDED.hours, format = EXCLUDED.format,
                assigned = EXCLUDED.assigned, region = EXCLUDED.region
            WHERE workspace_branches.postal_index = EXCLUDED.postal_index
              AND workspace_branches IS DISTINCT FROM EXCLUDED;
            GET DIAGNOSTICS affected = ROW_COUNT;
            changed := changed OR affected > 0;

            SELECT p.ops_index INTO unlinked_index
            FROM analyst_2026.ops_passports p
            WHERE NOT EXISTS (
                SELECT 1 FROM workspace_branches b WHERE b.ops_index = p.ops_index
            )
            ORDER BY p.ops_index LIMIT 1;
            IF FOUND THEN
                RAISE EXCEPTION 'Cannot link snapshot passport % to a workspace branch',
                    unlinked_index;
            END IF;

            RETURN changed;
        END;
        $$;
    """)
    op.execute("""
        UPDATE workspace_revision SET revision = gen_random_uuid()
        WHERE id = 1 AND analyst_2026.sync_catalog()
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION analyst_2026.sync_catalog()")
    op.drop_constraint(
        "workspace_branch_matching_index", "workspace_branches", type_="check"
    )
    op.drop_constraint(
        "workspace_branch_passport_fk", "workspace_branches", type_="foreignkey"
    )
    op.drop_constraint(
        "workspace_branch_ops_index_key", "workspace_branches", type_="unique"
    )
    op.drop_column("workspace_branches", "ops_index")
