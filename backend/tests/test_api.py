import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.schemas import Receipt
from backend.app.repository import (
    InMemoryWorkspaceRepository,
    RevisionConflict,
    load_demo_branches,
)


def receipt(**overrides):
    return {
        "branchId": "DEMO-MSK-01",
        "period": "2026-11",
        "resource": "water",
        "quantity": 0,
        "source": {"kind": "manual"},
        **overrides,
    }


class ApiTests(TestCase):
    def setUp(self):
        self.repo = InMemoryWorkspaceRepository(load_demo_branches())
        self.client = self.enterContext(TestClient(create_app(self.repo)))

    def snapshot(self):
        response = self.client.get("/api/receipts")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def save(self, revision, *receipts):
        return self.client.post(
            "/api/receipts/batch",
            json={"expectedRevision": revision, "receipts": receipts},
        )

    def test_health_and_catalog(self):
        self.assertEqual(self.client.get("/api/health").json(), {"status": "ok"})
        response = self.client.get("/api/branches")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["index"], "101000")

    def test_batch_preserves_zero_and_provenance(self):
        initial = self.snapshot()
        rows = [
            receipt(),
            receipt(
                resource="gas",
                quantity=2.5,
                amount=0,
                source={"kind": "file", "name": "meter.json", "row": 2},
            ),
        ]
        result = self.save(initial["revision"], *rows)
        self.assertEqual(result.status_code, 200, result.text)
        saved = result.json()
        self.assertEqual(saved["receipts"], rows)
        self.assertNotEqual(saved["revision"], initial["revision"])
        self.assertEqual(self.snapshot(), saved)
        self.assertEqual(self.save(saved["revision"], *rows).json(), saved)

    def test_stale_revision_cannot_replace_or_add_rows(self):
        initial = self.snapshot()["revision"]
        saved = self.save(initial, receipt()).json()
        conflict = self.save(
            initial, receipt(quantity=17), receipt(resource="heat", quantity=2)
        )
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["detail"]["code"], "revision_conflict")
        self.assertEqual(self.snapshot(), saved)

        updated = self.save(saved["revision"], receipt(quantity=17))
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["receipts"], [receipt(quantity=17)])

    def test_unknown_branch_rejects_the_whole_batch(self):
        initial = self.snapshot()
        invalid = self.save(initial["revision"], receipt(), receipt(branchId="unknown"))
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(invalid.json()["detail"]["code"], "unknown_branch")
        self.assertEqual(self.snapshot(), initial)

    def test_bad_requests_never_store_valid_prefix(self):
        initial = self.snapshot()
        invalid_rows = [
            receipt(quantity=True),
            receipt(quantity="1"),
            receipt(quantity=-1),
            receipt(period="2026-13"),
            receipt(resource="other"),
            receipt(source={"kind": "demo"}),
            receipt(source={"kind": "file", "name": "bad.json", "row": False}),
            receipt(quantity=10**12, tariff=2),
        ]
        for row in invalid_rows:
            with self.subTest(row=row):
                response = self.save(initial["revision"], receipt(), row)
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(response.json()["detail"]["code"], "invalid_payload")
                self.assertEqual(self.snapshot(), initial)

    def test_duplicate_keys_invalid_revision_and_empty_batches(self):
        initial = self.snapshot()
        for revision, rows in [
            (initial["revision"], [receipt(), receipt(quantity=2)]),
            ("not-a-revision", [receipt()]),
            (initial["revision"], []),
        ]:
            with self.subTest(revision=revision, rows=rows):
                self.assertEqual(self.save(revision, *rows).status_code, 422)
                self.assertEqual(self.snapshot(), initial)

    def test_default_apps_have_separate_in_memory_state(self):
        settings = Settings(_env_file=None, database_url=None)
        with TestClient(create_app(settings=settings)) as fresh:
            self.assertEqual(fresh.get("/api/receipts").json()["receipts"], [])
            self.assertNotEqual(
                fresh.get("/api/receipts").json()["revision"],
                self.snapshot()["revision"],
            )


class RepositoryTests(TestCase):
    def test_two_writers_cannot_use_the_same_revision(self):
        repo = InMemoryWorkspaceRepository(load_demo_branches())
        revision = asyncio.run(repo.receipt_snapshot()).revision
        ready = Barrier(2)

        def save(quantity):
            ready.wait(timeout=5)
            try:
                asyncio.run(
                    repo.save_receipts(
                        (Receipt.model_validate(receipt(quantity=quantity)),), revision
                    )
                )
                return quantity
            except RevisionConflict:
                return None

        with ThreadPoolExecutor(max_workers=2) as workers:
            winners = [
                value for value in workers.map(save, [1, 2]) if value is not None
            ]
        self.assertEqual(len(winners), 1)
        self.assertEqual(
            [row.quantity for row in asyncio.run(repo.receipt_snapshot()).receipts], winners
        )
