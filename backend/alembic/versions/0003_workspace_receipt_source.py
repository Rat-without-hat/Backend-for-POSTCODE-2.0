"""Проверка источника квитанции при записи в PostgreSQL."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        r"""
        CREATE FUNCTION workspace_receipt_source_is_valid(source json)
        RETURNS boolean
        LANGUAGE sql IMMUTABLE STRICT
        SET search_path = pg_catalog
        AS $validate$
          SELECT COALESCE(
            CASE document->>'kind'
              WHEN 'manual' THEN document = '{"kind":"manual"}'::jsonb
              WHEN 'file' THEN
                document - ARRAY['kind', 'name', 'sheet', 'row'] = '{}'::jsonb
                AND jsonb_typeof(document->'name') = 'string'
                AND char_length(document->>'name') BETWEEN 1 AND 255
                AND (
                  document->'sheet' IS NULL OR document->'sheet' = 'null'::jsonb
                  OR (jsonb_typeof(document->'sheet') = 'string'
                      AND char_length(document->>'sheet') BETWEEN 1 AND 255)
                )
                AND jsonb_typeof(document->'row') = 'number'
                AND CASE WHEN row_text ~ '^[1-9][0-9]{0,6}$'
                         THEN row_text::integer <= 5242881 ELSE false END
              ELSE false
            END, false
          )
          FROM (
            SELECT normalized::jsonb AS document, normalized::json->>'row' AS row_text
            -- JSONB не принимает U+0000. Для проверки заменяем его символом
            -- той же длины, сохраняя исходный JSON в таблице.
            FROM (SELECT replace(source::text, $nul$\u0000$nul$, $sub$\u0001$sub$) AS normalized) AS input
          ) AS fields
        $validate$
        """
    )
    op.create_check_constraint(
        "workspace_receipt_source",
        "workspace_receipts",
        "workspace_receipt_source_is_valid(source)",
    )


def downgrade() -> None:
    op.drop_constraint("workspace_receipt_source", "workspace_receipts", type_="check")
    op.execute("DROP FUNCTION workspace_receipt_source_is_valid(json)")
