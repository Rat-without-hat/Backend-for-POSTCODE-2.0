import asyncio
import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from backend.app.config import Settings
from backend.app.load_dataset import DATA, TABLES, csv_rows, load_dataset
from backend.app.main import create_app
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

        with TestClient(create_app(settings=Settings())) as client:
            branches = client.get("/api/branches").json()
            self.assertEqual(len(branches), 36)
            self.assertEqual(len({branch["region"] for branch in branches}), 6)
            self.assertEqual([b["id"] for b in branches if b["assigned"]], ["390010"])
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
            removed_branch = client.post("/api/receipts/batch", json={
                "expectedRevision": current["revision"],
                "receipts": [test_postgres.receipt(branchId="350022")],
            })
            self.assertEqual(removed_branch.status_code, 422)
