from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient

from backend.app.main import create_app


BRANCH_PATH = "/api/branches"
BRANCH_DATA = {
    "index": "012345",
    "region": "Московская область",
    "city": "Подольск",
    "address": "ул. Почтовая, 1",
    "area": 120,
    "floors": 2,
    "hours": "09:00–18:00",
    "format": "Городское",
}


class BranchApiTests(TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(create_app()))

    def test_create_lists_branch_and_allows_receipts(self):
        catalog = self.client.get(BRANCH_PATH).json()
        snapshot = self.client.get("/api/receipts").json()

        response = self.client.post(BRANCH_PATH, json=BRANCH_DATA)

        self.assertEqual(response.status_code, 201, response.text)
        created = response.json()
        self.assertEqual(UUID(created["id"]).version, 4)
        self.assertEqual(
            created, {**BRANCH_DATA, "id": created["id"], "assigned": False}
        )
        self.assertEqual(
            self.client.get(BRANCH_PATH).json(), [*catalog, created]
        )
        self.assertEqual(self.client.get("/api/receipts").json(), snapshot)

        receipt = {
            "branchId": created["id"],
            "period": "2026-11",
            "resource": "water",
            "quantity": 15,
            "source": {"kind": "manual"},
        }
        saved = self.client.post(
            "/api/receipts/batch",
            json={
                "expectedRevision": snapshot["revision"],
                "receipts": [receipt],
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["receipts"], [receipt])

    def test_different_locations_can_share_some_fields(self):
        locations = [
            BRANCH_DATA,
            {**BRANCH_DATA, "index": "012346"},
            {**BRANCH_DATA, "region": "Москва"},
            {**BRANCH_DATA, "city": "Климовск"},
            {**BRANCH_DATA, "address": "ул. Почтовая, 2"},
        ]
        ids = set()
        for data in locations:
            with self.subTest(data=data):
                response = self.client.post(BRANCH_PATH, json=data)
                self.assertEqual(response.status_code, 201, response.text)
                ids.add(response.json()["id"])
        self.assertEqual(len(ids), len(locations))

    def test_duplicate_does_not_overwrite_branch(self):
        response = self.client.post(
            BRANCH_PATH, json={**BRANCH_DATA, "city": " Подольск "}
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["city"], "Подольск")
        catalog = self.client.get(BRANCH_PATH).json()

        duplicate = self.client.post(
            BRANCH_PATH, json={**BRANCH_DATA, "area": 300}
        )

        self.assertEqual(duplicate.status_code, 409, duplicate.text)
        self.assertEqual(
            duplicate.json()["detail"]["code"], "duplicate_branch"
        )
        self.assertEqual(self.client.get(BRANCH_PATH).json(), catalog)

    def test_duplicate_of_a_demo_branch_is_rejected(self):
        catalog = self.client.get(BRANCH_PATH).json()
        self.assertEqual(catalog[0]["id"], "DEMO-MSK-01")
        data = {field: catalog[0][field] for field in BRANCH_DATA}

        response = self.client.post(BRANCH_PATH, json=data)

        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.client.get(BRANCH_PATH).json(), catalog)

    def test_invalid_data_leaves_workspace_unchanged(self):
        catalog = self.client.get(BRANCH_PATH).json()
        snapshot = self.client.get("/api/receipts").json()
        invalid_fields = {
            "index": ["12345", "1234567", "12345a", "１２３４５６", "123456\n", 123456],
            "region": ["", "  \t", 123],
            "city": ["  "],
            "address": ["  "],
            "area": [0, -1, 1.5, 1.0, True, "1"],
            "floors": [0, -1, 1.5, 1.0, False, "1"],
            "hours": ["  "],
            "format": ["  "],
            "id": ["custom-id"],
            "assigned": [True],
            "name": ["Новое отделение"],
        }
        invalid_requests = [
            (field, {**BRANCH_DATA, field: value})
            for field, values in invalid_fields.items()
            for value in values
        ]
        for missing in BRANCH_DATA:
            incomplete = BRANCH_DATA.copy()
            del incomplete[missing]
            invalid_requests.append((missing, incomplete))

        for field, data in invalid_requests:
            with self.subTest(field=field, data=data):
                response = self.client.post(BRANCH_PATH, json=data)
                self.assertEqual(response.status_code, 422, response.text)
                detail = response.json()["detail"]
                self.assertEqual(detail["code"], "invalid_payload")
                self.assertEqual(detail["issues"][0]["path"], ["body", field])

        self.assertEqual(self.client.get(BRANCH_PATH).json(), catalog)
        self.assertEqual(self.client.get("/api/receipts").json(), snapshot)

    def test_parallel_requests_create_only_one_branch(self):
        catalog = self.client.get(BRANCH_PATH).json()
        workers_count = 8
        ready = Barrier(workers_count)

        def create(_):
            ready.wait(timeout=5)
            return self.client.post(BRANCH_PATH, json=BRANCH_DATA)

        with ThreadPoolExecutor(max_workers=workers_count) as workers:
            responses = list(workers.map(create, range(workers_count)))

        self.assertCountEqual(
            [response.status_code for response in responses],
            [201] + [409] * (workers_count - 1),
        )
        created = next(
            response.json() for response in responses
            if response.status_code == 201
        )
        self.assertEqual(
            self.client.get(BRANCH_PATH).json(), [*catalog, created]
        )

    def test_generated_id_collision_is_retried_without_overwriting(self):
        first = self.client.post(BRANCH_PATH, json=BRANCH_DATA)
        self.assertEqual(first.status_code, 201, first.text)
        existing_id = UUID(first.json()["id"])
        next_id = UUID("8aa99a70-dcc3-4eb3-b73a-fa69a432a580")
        catalog = self.client.get(BRANCH_PATH).json()

        with patch(
            "backend.app.branch_service.uuid4",
            side_effect=[existing_id, next_id],
        ):
            response = self.client.post(
                BRANCH_PATH, json={**BRANCH_DATA, "index": "012346"}
            )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["id"], str(next_id))
        self.assertEqual(
            self.client.get(BRANCH_PATH).json(), [*catalog, response.json()]
        )
