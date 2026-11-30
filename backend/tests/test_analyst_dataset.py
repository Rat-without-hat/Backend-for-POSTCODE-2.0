import asyncio
import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError, IntegrityError

from backend.app.config import Settings
from backend.app.database import create_database_engine
from backend.app.load_dataset import DATA, TABLES, csv_rows, load_dataset
from backend.app.main import create_app
from backend.app.postgres_repository import PostgresWorkspaceRepository
from backend.tests import test_postgres


class AnalystCsvTests(TestCase):
    def test_recommendations_recover_quoted_rows_from_the_csv(self):
        rows = csv_rows(DATA / "ai_recommendations.csv")
        self.assertEqual(len(rows), 12)
        by_id = {row["rec_id"]: row for row in rows}
        self.assertEqual(by_id["REC-002"]["ops_index"], "391480")
        self.assertIn("доводчик, температура", by_id["REC-008"]["problem_reason"])
        self.assertEqual(by_id["REC-001"]["annual_saving_rub"], "70367.03")


@skipUnless(os.environ.get("POSTCODE_TEST_DATABASE_URL"), "set POSTCODE_TEST_DATABASE_URL")
class AnalystPostgresTests(TestCase):
    setUp = test_postgres.PostgresTests.setUp
    execute = staticmethod(test_postgres.PostgresTests.execute)

    def test_load_history_and_save_example_without_changing_source(self):
        counts = asyncio.run(load_dataset(self.url, DATA))
        self.assertEqual(len(counts), 17)
        self.assertEqual(sum(counts.values()), 3467)
        self.assertEqual(counts["readings"], 1380)
        self.assertEqual(counts["bills_and_ocr"], 1067)
        self.assertEqual(
            asyncio.run(self.execute(self.url, "SELECT count(*) FROM ops_passports")),
            [(36,)],
        )

        with TestClient(create_app(settings=Settings())) as client:
            branches = client.get("/api/branches").json()
            self.assertEqual(len(branches), 36)
            self.assertEqual(len({branch["region"] for branch in branches}), 6)
            self.assertFalse(any(b["assigned"] for b in branches))
            self.assertEqual(next(b["area"] for b in branches if b["id"] == "390010"), 248.7)
            history = client.get("/api/history").json()
            rows = history["receipts"]
            self.assertEqual(len(rows), 1104)
            self.assertEqual(sum(row["resource"] == "coal" for row in rows), 48)
            self.assertEqual(len(history["recommendations"]), 12)
            recommendation = next(r for r in history["recommendations"] if r["id"] == "REC-001")
            self.assertEqual(recommendation["annualSaving"], 70367.03)

            archive_rows = json.loads((DATA / "import_2026_all.json").read_text(encoding="utf-8-sig"))
            historical = {(r["branchId"], r["period"], r["resource"]): r for r in rows}
            for row in archive_rows:
                actual = historical[row["branchId"], row["period"], row["resource"]]
                self.assertAlmostEqual(actual["quantity"], row["quantity"])
                self.assertAlmostEqual(actual["amount"], row["amount"])
            self.assertTrue(any(row["flagged"] for row in rows))

            snapshot = client.get("/api/receipts").json()
            self.assertEqual(snapshot["receipts"], [])
            payload = [
                {k: v for k, v in row.items() if k != "unit"}
                | {"source": {"kind": "file", "name": "import_2026_all.json", "row": number}}
                for number, row in enumerate(archive_rows, 1)
            ]
            response = client.post("/api/receipts/batch", json={
                "expectedRevision": snapshot["revision"], "receipts": payload,
            })
            self.assertEqual(response.status_code, 200, response.text[:1000])
            self.assertEqual(len(response.json()["receipts"]), 1056)

        self.assertEqual(asyncio.run(load_dataset(self.url, DATA)), counts)
        with TestClient(create_app(settings=Settings())) as client:
            self.assertEqual(client.get("/api/receipts").json(), response.json())
            self.assertEqual(client.get("/api/history").json(), history)

    def test_migration_backfills_existing_snapshot_without_changing_branch_id(self):
        command.downgrade(self.config, "0004")
        statements = (
            "INSERT INTO regions (id, code, name, timezone) "
            "VALUES (9001, '62', 'Previous name', 'Europe/Moscow')",
            "INSERT INTO analyst_2026.ops_list VALUES "
            "('390010', 62, 'Рязанская область', 'г. Рязань', 'город', 'ул. Бронная, 13')",
            "INSERT INTO analyst_2026.ops_passports VALUES "
            "('390010', 62, 'г. Рязань', 'город', 'ул. Бронная, 13', 'Встроенное в МКД', "
            "'E', 248.7, 'Кирпич', 'Дерево', 'Электрокотёл', false, 'Электробойлер', "
            "'LED', true, false, 'Пн-Сб 08:00-20:00', 5, 24.9, "
            "jsonb_build_object('building_year', 1982))",
            "INSERT INTO workspace_branches "
            "(id, postal_index, city, address, area, hours, format, assigned) "
            "VALUES ('legacy-ryazan', '390010', 'Рязань', 'Old', 250, 'Old', 'город', false)",
            "INSERT INTO workspace_receipts (branch_id, period, resource, quantity, source) "
            "VALUES ('legacy-ryazan', '2026-11', 'water', 10, json_build_object('kind', 'manual'))",
        )
        for sql in statements:
            asyncio.run(self.execute(self.url, sql))

        command.upgrade(self.config, "head")
        command.check(self.config)
        [(passport,)] = asyncio.run(self.execute(self.url, """
            SELECT jsonb_build_object(
                'region_id', p.region_id, 'code', r.code, 'name', r.name,
                'area', p.total_area_m2, 'schedule', p.work_schedule,
                'energy_class', p.energy_class, 'closer', p.door_closer_condition,
                'attributes', p.custom_attributes
            )
            FROM workspace_branches b
            JOIN ops_passports p USING (ops_index)
            JOIN regions r ON r.id = p.region_id
            WHERE b.id = 'legacy-ryazan'
        """))
        self.assertEqual(passport, {
            "region_id": 9001, "code": "62", "name": "Рязанская область",
            "area": 248.7, "schedule": {"text": "Пн-Сб 08:00-20:00"},
            "energy_class": "E", "closer": "broken",
            "attributes": {"building_year": 1982, "avg_indoor_temp_c": 24.9},
        })
        self.assertEqual(asyncio.run(self.execute(self.url, """
            SELECT id, origin FROM workspace_branches
            WHERE id IN ('legacy-ryazan', 'DEMO-MSK-01') ORDER BY id
        """)), [("DEMO-MSK-01", "legacy"), ("legacy-ryazan", "analyst")])
        for index, constraint in (
            ("390010", "workspace_branch_ops_index_key"),
            ("999999", "workspace_branch_passport_fk"),
        ):
            with self.subTest(index=index), self.assertRaisesRegex(IntegrityError, constraint):
                asyncio.run(self.execute(self.url, """
                    INSERT INTO workspace_branches
                        (id, ops_index, postal_index, city, address, area, hours, format, assigned)
                    VALUES ('another-branch', :index, :index, 'City', 'Street', 10, '', '', false)
                """, parameters={"index": index}))

        asyncio.run(self.execute(self.url, """
            UPDATE ops_passports SET address = 'Уточнённый адрес' WHERE ops_index = '390010'
        """))
        asyncio.run(load_dataset(self.url, DATA))
        with TestClient(create_app(settings=Settings())) as client:
            branches = client.get("/api/branches").json()
            branch = next(row for row in branches if row["id"] == "legacy-ryazan")
            self.assertEqual(branch["index"], "390010")
            self.assertEqual(branch["address"], "Уточнённый адрес")
            self.assertFalse(any(row["id"] == "390010" for row in branches))
            history = client.get("/api/history").json()
            for rows in history.values():
                ids = {row["branchId"] for row in rows}
                self.assertIn("legacy-ryazan", ids)
                self.assertNotIn("390010", ids)
            saved = client.get("/api/receipts").json()["receipts"]
            self.assertEqual(
                saved, [test_postgres.receipt(branchId="legacy-ryazan", quantity=10)]
            )

    def test_user_branch_is_visible_before_its_first_receipt_and_survives_reload(self):
        asyncio.run(load_dataset(self.url, DATA))
        asyncio.run(self.execute(self.url, """
            WITH new_passport AS (
                INSERT INTO ops_passports (
                    ops_index, region_id, settlement, address, timezone, total_area_m2,
                    has_night_thermostat, has_vestibule, is_archived, work_schedule
                )
                SELECT '399999', id, 'г. Рязань', 'Новая улица, 1', timezone, 85,
                       false, true, false, jsonb_build_object('text', 'Пн-Пт 09:00-18:00')
                FROM regions WHERE code = '62'
                RETURNING ops_index
            )
            INSERT INTO workspace_branches (
                id, ops_index, postal_index, city, address, area, hours, format, assigned
            )
            SELECT 'owned-branch', ops_index, ops_index, 'г. Рязань', 'Новая улица, 1', 85,
                   'Пн-Пт 09:00-18:00', 'Мобильное', false
            FROM new_passport
        """))
        with TestClient(create_app(settings=Settings())) as client:
            before = client.get("/api/receipts").json()
            self.assertEqual(before["receipts"], [])
            branches = {row["id"]: row for row in client.get("/api/branches").json()}
            new_branch = branches["owned-branch"]
            self.assertEqual(new_branch["index"], "399999")
            self.assertEqual(new_branch["format"], "Мобильное")

            receipt = test_postgres.receipt(branchId="owned-branch", quantity=42)
            response = client.post("/api/receipts/batch", json={
                "expectedRevision": before["revision"], "receipts": [receipt],
            })
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["receipts"], [receipt])

            asyncio.run(load_dataset(self.url, DATA))
            branches = {row["id"]: row for row in client.get("/api/branches").json()}
            self.assertEqual(branches["owned-branch"], new_branch)
            self.assertEqual(client.get("/api/receipts").json(), response.json())

        self.assertEqual(asyncio.run(self.execute(self.url, """
            SELECT origin FROM workspace_branches WHERE id = 'owned-branch'
        """)), [("user",)])

    def test_reload_preserves_edited_catalog_fields(self):
        asyncio.run(load_dataset(self.url, DATA))
        for sql in (
            "UPDATE regions SET name = 'Редакция названия' WHERE code = '62'",
            "UPDATE ops_passports SET address = 'Уточнённый адрес', work_schedule = '{}' "
            "WHERE ops_index = '390013'",
            "UPDATE workspace_branches SET format = 'Пользовательский формат', "
            "hours = 'График уточняется', assigned = true WHERE id = '390013'",
        ):
            asyncio.run(self.execute(self.url, sql))

        asyncio.run(load_dataset(self.url, DATA))
        with TestClient(create_app(settings=Settings())) as client:
            branch = next(
                row for row in client.get("/api/branches").json() if row["id"] == "390013"
            )
            self.assertEqual(branch["region"], "Редакция названия")
            self.assertEqual(branch["address"], "Уточнённый адрес")
            self.assertEqual(branch["format"], "Пользовательский формат")
            self.assertEqual(branch["hours"], "График уточняется")
            self.assertFalse(branch["assigned"])
        self.assertEqual(asyncio.run(self.execute(self.url, """
            SELECT assigned FROM workspace_branches WHERE id = '390013'
        """)), [(True,)])

    def test_archived_branches_keep_history_but_reject_receipt_batches(self):
        asyncio.run(load_dataset(self.url, DATA))
        with TestClient(create_app(settings=Settings())) as client:
            history = client.get("/api/history").json()
            initial = client.get("/api/receipts").json()
            receipt = test_postgres.receipt(branchId="390010", quantity=20)
            response = client.post("/api/receipts/batch", json={
                "expectedRevision": initial["revision"], "receipts": [receipt],
            })
            self.assertEqual(response.status_code, 200, response.text)
            saved = response.json()

            asyncio.run(self.execute(self.url, """
                UPDATE ops_passports SET is_archived = true
                WHERE ops_index IN ('390010', '390015')
            """))
            self.assertEqual(client.get("/api/history").json(), history)
            self.assertIn("390010", {b["id"] for b in client.get("/api/branches").json()})
            active = test_postgres.receipt(branchId="390013")
            for rejected in (
                receipt | {"quantity": 21},
                receipt | {"resource": "electricity"},
                test_postgres.receipt(branchId="390015"),
            ):
                with self.subTest(receipt=rejected):
                    response = client.post("/api/receipts/batch", json={
                        "expectedRevision": saved["revision"], "receipts": [active, rejected],
                    })
                    self.assertEqual(response.status_code, 422, response.text)
                    self.assertEqual(response.json()["detail"]["code"], "inactive_branch")
                    self.assertEqual(client.get("/api/receipts").json(), saved)

    def test_import_rolls_back_if_legacy_branch_matching_is_ambiguous(self):
        asyncio.run(self.execute(self.url, """
            INSERT INTO workspace_branches
                (id, postal_index, city, address, area, hours, format, assigned, origin)
            VALUES ('old-a', '390010', 'City', 'A', 10, '', '', false, 'legacy'),
                   ('old-b', '390010', 'City', 'B', 10, '', '', false, 'legacy')
        """))

        with self.assertRaisesRegex(DBAPIError, "Cannot link snapshot passport 390010"):
            asyncio.run(load_dataset(self.url, DATA))

        self.assertEqual(asyncio.run(self.execute(self.url, """
            SELECT (SELECT count(*) FROM regions), (SELECT count(*) FROM ops_passports),
                   (SELECT count(*) FROM analyst_2026.ops_passports),
                   (SELECT count(*) FROM workspace_branches WHERE ops_index IS NOT NULL)
        """)), [(0, 0, 0, 0)])

    def test_regional_creation_and_branch_editing_are_independent(self):
        asyncio.run(self.execute(self.url, """
            INSERT INTO workspace_branches
                (id, postal_index, city, address, area, hours, format, assigned, origin)
            VALUES ('legacy-ryazan', '390010', 'City', 'Street', 10, '', '', false, 'legacy')
        """))
        asyncio.run(load_dataset(self.url, DATA))
        asyncio.run(self.execute(self.url, """
            INSERT INTO users (id, username, password_hash, role, is_active) VALUES
                (901, 'regional', 'unused', 'regional_manager', true),
                (902, 'branch', 'unused', 'ops_manager', true),
                (903, 'inactive', 'unused', 'regional_manager', false),
                (904, 'employee', 'unused', 'ops_employee', true)
        """))
        asyncio.run(self.execute(self.url, """
            INSERT INTO user_regions (user_id, region_id)
            SELECT id_to_grant, regions.id
            FROM regions CROSS JOIN (VALUES (901), (902), (903)) AS grants(id_to_grant)
            WHERE regions.code = '62'
        """))
        asyncio.run(self.execute(self.url, """
            INSERT INTO user_ops (user_id, ops_index) VALUES
                (901, '390010'), (902, '390013'), (903, '390010'), (904, '390010')
        """))
        region_ids = dict(asyncio.run(self.execute(self.url, "SELECT code, id FROM regions")))

        async def check_permissions() -> None:
            engine = create_database_engine(self.url)
            repository = PostgresWorkspaceRepository(engine)
            try:
                self.assertTrue(await repository.can_create_branch(901, region_ids["62"]))
                self.assertFalse(await repository.can_create_branch(901, region_ids["16"]))
                self.assertFalse(await repository.can_create_branch(902, region_ids["62"]))
                self.assertFalse(await repository.can_create_branch(903, region_ids["62"]))
                self.assertFalse(await repository.can_create_branch(999, region_ids["62"]))
                self.assertTrue(await repository.can_edit_branch(901, "legacy-ryazan"))
                self.assertFalse(await repository.can_edit_branch(901, "390010"))
                self.assertFalse(await repository.can_edit_branch(901, "390013"))
                self.assertTrue(await repository.can_edit_branch(902, "390013"))
                self.assertFalse(await repository.can_edit_branch(902, "legacy-ryazan"))
                self.assertFalse(await repository.can_edit_branch(903, "legacy-ryazan"))
                self.assertFalse(await repository.can_edit_branch(904, "legacy-ryazan"))
                self.assertFalse(await repository.can_edit_branch(901, "DEMO-MSK-01"))
                for user_id, expected in (
                    (901, {"legacy-ryazan"}), (902, {"390013"}),
                    (903, set()), (904, {"legacy-ryazan"}),
                ):
                    with self.subTest(user_id=user_id):
                        branches = await repository.list_branches(user_id=user_id)
                        self.assertEqual({b.id for b in branches if b.assigned}, expected)
            finally:
                await engine.dispose()

        # Reimporting the source preserves the real users and grants.
        asyncio.run(load_dataset(self.url, DATA))
        asyncio.run(check_permissions())

    def test_reload_rolls_back_on_invalid_rows_and_retires_removed_branches(self):
        asyncio.run(load_dataset(self.url, DATA))
        with (
            TemporaryDirectory() as tmp,
            TestClient(create_app(settings=Settings())) as client,
        ):
            removed = {"350020", "350022"}
            prior = client.get("/api/receipts").json()
            result = client.post("/api/receipts/batch", json={
                "expectedRevision": prior["revision"],
                "receipts": [test_postgres.receipt(branchId="350020")],
            })
            self.assertEqual(result.status_code, 200)
            self.assertTrue(removed <= {branch["id"] for branch in client.get("/api/branches").json()})
            previous_history = client.get("/api/history").json()
            for name in TABLES:
                rows = csv_rows(DATA / f"{name}.csv")
                with (Path(tmp) / f"{name}.csv").open("w", encoding="utf-8", newline="") as file:
                    writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(row for row in rows if row.get("ops_index") not in removed)

            readings = Path(tmp) / "readings.csv"
            data = readings.read_text(encoding="utf-8")
            invalid = data.replace(",2026,1,", ",2026,13,", 1)
            self.assertNotEqual(invalid, data)
            readings.write_text(invalid, encoding="utf-8")
            with self.assertRaises(IntegrityError):
                asyncio.run(load_dataset(self.url, Path(tmp)))
            self.assertEqual(client.get("/api/history").json(), previous_history)
            self.assertEqual(client.get("/api/receipts").json(), result.json())

            readings.write_text(data, encoding="utf-8")
            asyncio.run(load_dataset(self.url, Path(tmp)))
            visible = {branch["id"] for branch in client.get("/api/branches").json()}
            self.assertIn("350020", visible)
            self.assertNotIn("350022", visible)
            current = client.get("/api/receipts").json()
            self.assertNotEqual(current["revision"], result.json()["revision"])
            self.assertEqual(current["receipts"], result.json()["receipts"])
            for rejected in (
                test_postgres.receipt(branchId="350022"),
                test_postgres.receipt(branchId="350020", quantity=1),
                test_postgres.receipt(branchId="350020", resource="electricity"),
            ):
                with self.subTest(receipt=rejected):
                    response = client.post("/api/receipts/batch", json={
                        "expectedRevision": current["revision"], "receipts": [rejected],
                    })
                    self.assertEqual(response.status_code, 422, response.text)
                    self.assertEqual(response.json()["detail"]["code"], "inactive_branch")
                    self.assertEqual(client.get("/api/receipts").json(), current)

        # The upgrade must recognize retired imports even after they have left ops_list.
        command.downgrade(self.config, "0005")
        command.upgrade(self.config, "head")
        with TestClient(create_app(settings=Settings())) as client:
            self.assertEqual({b["id"] for b in client.get("/api/branches").json()}, visible)
            self.assertEqual(client.get("/api/receipts").json(), current)
            asyncio.run(load_dataset(self.url, DATA))
            restored = client.get("/api/receipts").json()
            receipt = test_postgres.receipt(branchId="350020", quantity=1)
            response = client.post("/api/receipts/batch", json={
                "expectedRevision": restored["revision"], "receipts": [receipt],
            })
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["receipts"], [receipt])
