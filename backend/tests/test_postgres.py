import asyncio
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from json import dumps
from pathlib import Path
from threading import Barrier
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.repository import load_demo_branches

from backend.tests.test_api import receipt


class DatabaseSettingsTests(TestCase):
    def test_postgres_url_preserves_encoded_password_and_ssl_mode(self):
        connection = Settings(
            database_url="postgresql://test:a%25b@localhost/database?sslmode=verify-full"
        ).postgres_url()
        self.assertEqual(connection.drivername, "postgresql+asyncpg")
        self.assertEqual(connection.password, "a%b")
        self.assertEqual(dict(connection.query), {"ssl": "verify-full"})

    def test_offline_migration_from_backend_directory(self):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("CREATE TYPE resourcetype AS ENUM"), 1)
        self.assertIn("CREATE INDEX idx_ops_address_search", result.stdout)
        self.assertIn("CREATE TABLE workspace_receipts", result.stdout)
        self.assertIn("ADD CONSTRAINT workspace_branch_passport_required", result.stdout)


@skipUnless(
    os.environ.get("POSTCODE_TEST_DATABASE_URL"), "set POSTCODE_TEST_DATABASE_URL"
)
class PostgresTests(TestCase):
    def setUp(self):
        admin = Settings(
            database_url=os.environ["POSTCODE_TEST_DATABASE_URL"]
        ).postgres_url()
        db_name = f"postcode_test_{uuid4().hex}"
        asyncio.run(
            self.execute(admin, f'CREATE DATABASE "{db_name}"', autocommit=True)
        )
        self.addCleanup(
            lambda: asyncio.run(
                self.execute(admin, f'DROP DATABASE "{db_name}"', autocommit=True)
            )
        )
        self.url = admin.set(database=db_name)
        self.enterContext(
            patch.dict(
                os.environ, DATABASE_URL=self.url.render_as_string(hide_password=False)
            )
        )
        self.config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        command.upgrade(self.config, "head")

    @staticmethod
    async def execute(url, sql, *, autocommit=False, parameters=None):
        engine = create_async_engine(url, hide_parameters=True)
        try:
            async with engine.connect() as connection:
                if autocommit:
                    await connection.execution_options(isolation_level="AUTOCOMMIT")
                result = await connection.execute(text(sql), parameters)
                rows = result.all() if result.returns_rows else None
                await connection.commit()
                return rows
        finally:
            await engine.dispose()

    def test_migrations_round_trip_and_match_metadata(self):
        command.check(self.config)
        command.downgrade(self.config, "base")
        rows = asyncio.run(
            self.execute(
                self.url,
                "SELECT typname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace "
                "WHERE n.nspname = 'public' AND t.typtype = 'e'",
            )
        )
        self.assertEqual(rows, [])
        command.upgrade(self.config, "head")
        with TestClient(create_app()) as client:
            expected = [
                branch.model_dump(mode="json", exclude_none=True) for branch in load_demo_branches()
            ]
            self.assertEqual(client.get("/api/branches").json(), expected)
            self.assertEqual(client.get("/api/history").json(), {"receipts": [], "recommendations": []})

        asyncio.run(
            self.execute(
                self.url,
                "INSERT INTO regions (code, name, timezone) VALUES ('77', 'Moscow', 'Europe/Moscow')",
            )
        )
        asyncio.run(
            self.execute(
                self.url,
                "INSERT INTO ops_passports (ops_index, region_id, settlement, address, timezone, "
                "total_area_m2, has_night_thermostat, has_vestibule, is_archived) "
                "SELECT '101000', id, 'Moscow', 'Test', 'Europe/Moscow', 100, false, false, false "
                "FROM regions WHERE code = '77'",
            )
        )
        add_reading = (
            "INSERT INTO readings (ops_index, resource_type, year, month, consumption) "
            "VALUES ('101000', 'water_cold', 2026, 11, 1) RETURNING created_at"
        )
        [(created_at,)] = asyncio.run(self.execute(self.url, add_reading))
        self.assertIsNotNone(created_at.utcoffset())
        with self.assertRaises(IntegrityError):
            asyncio.run(self.execute(self.url, add_reading))

        [(vat,)] = asyncio.run(
            self.execute(
                self.url,
                "INSERT INTO reading_charges (reading_id, zone, volume, rate_rub, unit_code, vat_pct) "
                "SELECT id, 'single', 999999499999.999, 100000.0001, 'm3', 0.01 "
                "FROM readings RETURNING vat_rub",
            )
        )
        self.assertEqual(vat, Decimal("9999995009999.98"))
        with self.assertRaises(IntegrityError):
            asyncio.run(
                self.execute(
                    self.url,
                    "INSERT INTO custom_field_definitions (entity_type, field_name, field_label, "
                    "field_type, is_required, is_active, sort_order) "
                    "VALUES ('ops', 'example', 'Example', 'select', false, true, 0)",
                )
            )

    def test_domain_passport_is_required_for_user_and_analyst_branches(self):
        for origin in ("user", "analyst"):
            with self.subTest(origin=origin), self.assertRaisesRegex(
                IntegrityError, "workspace_branch_passport_required"
            ):
                asyncio.run(self.execute(self.url, """
                    INSERT INTO workspace_branches (
                        id, postal_index, city, address, area, hours, format, assigned, origin
                    ) VALUES ('unlinked', '399999', 'City', 'Street', 10, '', '', false, :origin)
                """, parameters={"origin": origin}))
            with self.subTest(origin=origin), self.assertRaisesRegex(
                IntegrityError, "workspace_branch_passport_required"
            ):
                asyncio.run(self.execute(self.url, """
                    UPDATE workspace_branches SET origin = :origin WHERE id = 'DEMO-MSK-01'
                """, parameters={"origin": origin}))

        self.assertEqual(asyncio.run(self.execute(self.url, """
            SELECT origin, ops_index FROM workspace_branches WHERE id = 'DEMO-MSK-01'
        """)), [("legacy", None)])

    def test_passport_migration_stops_before_changing_existing_invalid_rows(self):
        command.downgrade(self.config, "0006")
        asyncio.run(self.execute(self.url, """
            INSERT INTO workspace_branches (
                id, postal_index, city, address, area, hours, format, assigned, origin
            ) VALUES ('manual-unlinked', '399999', 'City', 'Street', 10, '', '', false, 'user'),
                     ('analyst-unlinked', '391111', 'City', 'Street', 10, '', '', false, 'analyst')
        """))
        asyncio.run(self.execute(self.url, """
            INSERT INTO workspace_receipts (branch_id, period, resource, quantity, source)
            VALUES ('manual-unlinked', '2026-11', 'water', 15, json_build_object('kind', 'manual'))
        """))

        with self.assertRaisesRegex(IntegrityError, "without a domain passport") as failure:
            command.upgrade(self.config, "head")
        self.assertIn("manual-unlinked", str(failure.exception))
        self.assertIn("analyst-unlinked", str(failure.exception))
        self.assertEqual(
            asyncio.run(self.execute(self.url, "SELECT version_num FROM alembic_version")),
            [("0006",)],
        )
        self.assertEqual(asyncio.run(self.execute(self.url, """
            SELECT id, origin, ops_index FROM workspace_branches WHERE id LIKE '%-unlinked'
            ORDER BY id
        """)), [("analyst-unlinked", "analyst", None), ("manual-unlinked", "user", None)])
        self.assertEqual(asyncio.run(self.execute(self.url, """
            SELECT branch_id, quantity FROM workspace_receipts
        """)), [("manual-unlinked", Decimal("15"))])

    def test_database_rejects_sources_the_api_cannot_read(self):
        def insert_source(source):
            return asyncio.run(
                self.execute(
                    self.url,
                    "INSERT INTO workspace_receipts "
                    "(branch_id, period, resource, quantity, source) "
                    "VALUES ('DEMO-MSK-01', '2026-11', 'water', 0, CAST(:source AS json)) "
                    "ON CONFLICT ON CONSTRAINT workspace_receipt_key "
                    "DO UPDATE SET source = excluded.source",
                    parameters={"source": dumps(source)},
                )
            )

        file = {"kind": "file", "name": "реестр.xlsx", "row": 1}
        for invalid in (
            {},
            None,
            [],
            {"kind": "other"},
            {"kind": "manual", "name": "реестр.xlsx"},
            {"kind": "file", "row": 1},
            {"kind": "file", "name": "реестр.xlsx"},
            {**file, "name": ""},
            {**file, "name": "я" * 256},
            {**file, "sheet": ""},
            {**file, "sheet": 1},
            {**file, "row": "1"},
            {**file, "row": 1.0},
            {**file, "row": True},
            {**file, "row": 0},
            {**file, "row": 5 * 1024 * 1024 + 2},
        ):
            with self.subTest(source=invalid), self.assertRaisesRegex(
                IntegrityError, "workspace_receipt_source"
            ):
                insert_source(invalid)

        with TestClient(create_app()) as client:
            for valid in (
                {"kind": "manual"},
                file,
                {**file, "sheet": None, "row": 5 * 1024 * 1024 + 1},
                {**file, "name": "я" * 254 + "\x00", "sheet": "\\u0000\x00"},
            ):
                with self.subTest(source=valid):
                    insert_source(valid)
                    response = client.get("/api/receipts")
                    self.assertEqual(response.status_code, 200, response.text)
                    expected = {key: value for key, value in valid.items() if value is not None}
                    self.assertEqual(response.json()["receipts"][0]["source"], expected)

    def test_batches_persist_and_conflicting_writes_are_atomic(self):
        def save(client, revision, *rows):
            return client.post(
                "/api/receipts/batch",
                json={"expectedRevision": revision, "receipts": rows},
            )

        def snapshot(client):
            response = client.get("/api/receipts")
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        with TestClient(create_app(), raise_server_exceptions=False) as first:
            initial = snapshot(first)
            self.assertEqual(initial["receipts"], [])
            invalid = save(
                first, initial["revision"], receipt(), receipt(branchId="unknown\x00")
            )
            self.assertEqual(invalid.status_code, 422, invalid.text)
            self.assertEqual(invalid.json()["detail"]["code"], "unknown_branch")
            self.assertEqual(snapshot(first), initial)

            asyncio.run(
                self.execute(
                    self.url,
                    "ALTER TABLE workspace_receipts ADD CHECK (quantity <> 13)",
                )
            )
            failed = save(
                first,
                initial["revision"],
                receipt(),
                receipt(resource="heat", quantity=13),
            )
            self.assertEqual(failed.status_code, 500, failed.text)
            self.assertEqual(snapshot(first), initial)

            rows = [
                receipt(),
                receipt(
                    resource="gas",
                    quantity=5e-324,
                    tariff=10**15,
                    amount=0,
                    source={
                        "kind": "file",
                        "name": "реестр.xlsx",
                        "sheet": "Лист\x00",
                        "row": 2,
                    },
                ),
            ]
            response = save(first, initial["revision"], *rows)
            self.assertEqual(response.status_code, 200, response.text)
            saved = response.json()
            self.assertNotEqual(saved["revision"], initial["revision"])
            self.assertEqual(saved["receipts"], rows)
            self.assertEqual(snapshot(first), saved)
            self.assertEqual(save(first, saved["revision"], *rows).json(), saved)

            with TestClient(create_app()) as second, ThreadPoolExecutor(2) as workers:
                barrier = Barrier(2)

                def compete(client, quantity):
                    barrier.wait(timeout=10)
                    return save(client, saved["revision"], receipt(quantity=quantity))

                attempts = [
                    workers.submit(compete, first, 1),
                    workers.submit(compete, second, 2),
                ]
                results = [attempt.result(timeout=15) for attempt in attempts]
                self.assertEqual(
                    sorted(result.status_code for result in results), [200, 409]
                )
                committed = next(
                    result.json() for result in results if result.status_code == 200
                )
                self.assertEqual(snapshot(first), committed)
                self.assertEqual(snapshot(second), committed)
                self.assertEqual(committed["receipts"][1], rows[1])

        with TestClient(create_app()) as restarted:
            self.assertEqual(snapshot(restarted), committed)
