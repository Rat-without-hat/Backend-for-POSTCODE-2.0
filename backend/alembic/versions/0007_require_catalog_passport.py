"""Require a domain passport for user and analyst catalog entries."""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

_CONSTRAINT = "workspace_branch_passport_required"


def upgrade() -> None:
    op.execute("SELECT id FROM workspace_revision WHERE id = 1 FOR UPDATE")
    op.execute("LOCK TABLE workspace_branches IN ACCESS EXCLUSIVE MODE")
    op.execute(f"""
        DO $$
        DECLARE
            invalid_branches text;
        BEGIN
            SELECT string_agg(format('%L (%s)', id, origin), ', ' ORDER BY id)
            INTO invalid_branches
            FROM (
                SELECT id, origin
                FROM workspace_branches
                WHERE origin <> 'legacy' AND ops_index IS NULL
                ORDER BY id LIMIT 10
            ) AS conflicts;
            IF invalid_branches IS NOT NULL THEN
                RAISE EXCEPTION USING
                    ERRCODE = 'check_violation',
                    CONSTRAINT = '{_CONSTRAINT}',
                    MESSAGE = 'Found user or analyst catalog entries without a domain passport',
                    DETAIL = 'Conflicting entries (up to 10): ' || invalid_branches,
                    HINT = 'Review catalog origin and passport links before applying revision 0007.';
            END IF;
        END;
        $$;
    """)
    op.create_check_constraint(
        _CONSTRAINT, "workspace_branches", "origin = 'legacy' OR ops_index IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_constraint(_CONSTRAINT, "workspace_branches", type_="check")
