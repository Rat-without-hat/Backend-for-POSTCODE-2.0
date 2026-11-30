import asyncio
import os
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from unittest import TestCase, skipUnless
from uuid import uuid4

from alembic import command
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel

from backend.app.database import create_database_engine
from backend.app.db_models import (
    ApiToken,
    Invitation,
    InvitationOps,
    InvitationRegion,
    OpsPassport,
    Region,
    User,
    UserRole,
    UserSession,
)
from backend.app.load_dataset import DATA, TABLES, load_dataset
from backend.tests import test_postgres

AUTH_TABLES = {"invitations", "invitation_ops", "invitation_regions", "user_sessions"}
CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
EXPIRES_AT = CREATED_AT + timedelta(days=1)
BEFORE_CREATION = CREATED_AT - timedelta(seconds=1)


def token_hash(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def invitation(**overrides) -> Invitation:
    return Invitation(
        **(
            {
                "token_hash": token_hash("invitation"),
                "role": UserRole.OPS_MANAGER,
                "created_at": CREATED_AT,
                "expires_at": EXPIRES_AT,
            }
            | overrides
        )
    )


def user_session(**overrides) -> UserSession:
    return UserSession(
        **(
            {
                "user_id": 101,
                "token_hash": token_hash("session"),
                "created_at": CREATED_AT,
                "expires_at": EXPIRES_AT,
            }
            | overrides
        )
    )


@skipUnless(
    os.environ.get("POSTCODE_TEST_DATABASE_URL"), "set POSTCODE_TEST_DATABASE_URL"
)
class AuthPostgresTests(TestCase):
    setUp = test_postgres.PostgresTests.setUp
    execute = staticmethod(test_postgres.PostgresTests.execute)

    def query(self, sql: str, **parameters):
        return asyncio.run(self.execute(self.url, sql, parameters=parameters))

    def save(self, *rows: SQLModel) -> None:
        async def save_rows() -> None:
            engine = create_database_engine(self.url)
            try:
                async with AsyncSession(engine, expire_on_commit=False) as session:
                    session.add_all(rows)
                    await session.commit()
                    for row in rows:
                        await session.refresh(row)
            finally:
                await engine.dispose()

        asyncio.run(save_rows())

    def seed_users(self) -> None:
        self.save(
            User(
                id=101,
                username="owner",
                password_hash="unused",
                role=UserRole.OPS_MANAGER,
            ),
            User(
                id=102,
                username="employee",
                password_hash="unused",
                role=UserRole.OPS_EMPLOYEE,
            ),
        )

    def seed_catalog(self) -> None:
        self.save(
            Region(id=201, code="77", name="Moscow"),
            Region(id=202, code="62", name="Ryazan"),
        )
        self.save(
            OpsPassport(
                ops_index="012345",
                region_id=201,
                settlement="Moscow",
                address="First street",
                total_area_m2=Decimal("100"),
            ),
            OpsPassport(
                ops_index="123456",
                region_id=201,
                settlement="Moscow",
                address="Second street",
                total_area_m2=Decimal("120"),
            ),
        )

    def test_invitation_with_and_without_creator(self):
        self.seed_users()
        existing = invitation(
            created_by=101,
            used_at=CREATED_AT,
            used_by=102,
            expires_at=EXPIRES_AT.astimezone(timezone(timedelta(hours=3))),
        )
        without_creator = invitation(
            token_hash=token_hash("cli invitation"),
            role=UserRole.OPS_EMPLOYEE,
            created_at=None,
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
        revoked = invitation(token_hash=token_hash("revoked"), revoked_at=CREATED_AT)
        self.save(existing, without_creator, revoked)

        self.assertIs(existing.role, UserRole.OPS_MANAGER)
        self.assertEqual(existing.created_by, 101)
        self.assertEqual((existing.used_at, existing.used_by), (CREATED_AT, 102))
        self.assertEqual(existing.expires_at, EXPIRES_AT)
        self.assertEqual(existing.expires_at.utcoffset(), timedelta(0))
        self.assertIs(without_creator.role, UserRole.OPS_EMPLOYEE)
        self.assertIsNone(without_creator.created_by)
        self.assertEqual(without_creator.created_at.utcoffset(), timedelta(0))
        self.assertNotEqual(existing.id, without_creator.id)
        self.assertEqual(revoked.revoked_at, CREATED_AT)

    def test_invitation_rejects_duplicate_hash(self):
        self.save(invitation())
        with self.assertRaisesRegex(IntegrityError, "invitations_token_hash_key"):
            self.save(invitation())

    def test_invitation_rejects_invalid_state(self):
        self.seed_users()
        for overrides, constraint in (
            ({"token_hash": "plain-token"}, "token_hash_format"),
            ({"expires_at": BEFORE_CREATION}, "expiry"),
            ({"expires_at": CREATED_AT}, "expiry"),
            ({"used_at": CREATED_AT}, "used_pair"),
            ({"used_by": 102}, "used_pair"),
            (
                {"used_at": CREATED_AT, "used_by": 102, "revoked_at": CREATED_AT},
                "used_or_revoked",
            ),
            ({"used_at": BEFORE_CREATION, "used_by": 102}, "used_time"),
            ({"revoked_at": BEFORE_CREATION}, "revoked_time"),
            ({"created_by": 999}, "created_by_fk"),
            ({"used_at": CREATED_AT, "used_by": 999}, "used_by_fk"),
        ):
            with self.subTest(overrides=overrides):
                with self.assertRaisesRegex(
                    IntegrityError, f"invitations_{constraint}"
                ):
                    self.save(invitation(**overrides))

    def test_invitation_preserves_user_history(self):
        self.seed_users()
        row = invitation(created_by=101, used_by=102, used_at=CREATED_AT)
        self.save(row)
        for user_id, constraint in ((101, "created_by_fk"), (102, "used_by_fk")):
            with self.subTest(user_id=user_id):
                with self.assertRaisesRegex(
                    IntegrityError, f"invitations_{constraint}"
                ):
                    self.query("DELETE FROM users WHERE id = :id", id=user_id)
        self.assertEqual(
            self.query("SELECT created_by, used_by FROM invitations"), [(101, 102)]
        )

    def test_multiple_assignments_and_invitation_delete_cascade(self):
        self.seed_catalog()
        row = invitation()
        self.save(row)
        self.save(
            InvitationOps(invitation_id=row.id, ops_index="012345"),
            InvitationOps(invitation_id=row.id, ops_index="123456"),
            InvitationRegion(invitation_id=row.id, region_id=201),
            InvitationRegion(invitation_id=row.id, region_id=202),
        )
        self.assertEqual(
            self.query("SELECT ops_index FROM invitation_ops ORDER BY ops_index"),
            [("012345",), ("123456",)],
        )
        self.assertEqual(
            self.query("SELECT region_id FROM invitation_regions ORDER BY region_id"),
            [(201,), (202,)],
        )
        self.query("DELETE FROM invitations WHERE id = :id", id=row.id)
        self.assertEqual(self.query("SELECT * FROM invitation_ops"), [])
        self.assertEqual(self.query("SELECT * FROM invitation_regions"), [])

    def test_assignments_reject_duplicates_and_missing_parents(self):
        self.seed_catalog()
        row = invitation()
        self.save(row)
        self.save(
            InvitationOps(invitation_id=row.id, ops_index="012345"),
            InvitationRegion(invitation_id=row.id, region_id=202),
        )
        cases = (
            (
                InvitationOps(invitation_id=row.id, ops_index="012345"),
                "invitation_ops_pkey",
            ),
            (
                InvitationOps(invitation_id=row.id, ops_index="999999"),
                "invitation_ops_passport_fk",
            ),
            (
                InvitationOps(invitation_id=uuid4(), ops_index="012345"),
                "invitation_ops_invitation_fk",
            ),
            (
                InvitationRegion(invitation_id=row.id, region_id=202),
                "invitation_regions_pkey",
            ),
            (
                InvitationRegion(invitation_id=row.id, region_id=999),
                "invitation_regions_region_fk",
            ),
            (
                InvitationRegion(invitation_id=uuid4(), region_id=202),
                "invitation_regions_invitation_fk",
            ),
        )
        for link, constraint in cases:
            with self.subTest(constraint=constraint), self.assertRaisesRegex(
                IntegrityError, constraint
            ):
                self.save(link)

        with self.assertRaisesRegex(IntegrityError, "invitation_ops_passport_fk"):
            self.query("DELETE FROM ops_passports WHERE ops_index = '012345'")
        with self.assertRaisesRegex(IntegrityError, "invitation_regions_region_fk"):
            self.query("DELETE FROM regions WHERE id = 202")

    def test_multiple_sessions_revocation_and_user_delete_cascade(self):
        self.seed_users()
        first = user_session()
        second = user_session(token_hash=token_hash("second session"))
        other_user = user_session(user_id=102, token_hash=token_hash("other user"))
        self.save(first, second, other_user)

        self.assertNotEqual(first.id, second.id)
        self.assertEqual(
            self.query("SELECT count(*) FROM user_sessions WHERE user_id = 101"), [(2,)]
        )
        self.query(
            "UPDATE user_sessions SET revoked_at = created_at WHERE id = :id",
            id=second.id,
        )
        self.assertEqual(
            self.query(
                "SELECT revoked_at FROM user_sessions WHERE id = :id", id=second.id
            ),
            [(CREATED_AT,)],
        )
        self.query("DELETE FROM users WHERE id = 101")
        self.assertEqual(self.query("SELECT user_id FROM user_sessions"), [(102,)])

    def test_session_rejects_duplicate_hash(self):
        self.seed_users()
        self.save(user_session())
        with self.assertRaisesRegex(IntegrityError, "user_sessions_token_hash_key"):
            self.save(user_session(user_id=102))

    def test_session_rejects_invalid_state(self):
        self.seed_users()
        for overrides, constraint in (
            ({"token_hash": "A" * 64}, "token_hash_format"),
            ({"user_id": 999}, "user_fk"),
            ({"expires_at": BEFORE_CREATION}, "expiry"),
            ({"expires_at": CREATED_AT}, "expiry"),
            ({"revoked_at": BEFORE_CREATION}, "revoked_time"),
        ):
            with self.subTest(overrides=overrides):
                with self.assertRaisesRegex(
                    IntegrityError, f"user_sessions_{constraint}"
                ):
                    self.save(user_session(**overrides))

    def test_auth_migration_round_trip_preserves_enum_and_existing_data(self):
        def existing_data():
            tables = (
                "users",
                "api_tokens",
                "regions",
                "ops_passports",
                "workspace_branches",
                "workspace_receipts",
                "workspace_revision",
                *(f"analyst_2026.{table}" for table in TABLES),
            )
            return dict(
                self.query(
                    " UNION ALL ".join(
                        f"SELECT '{table}', "
                        f"jsonb_agg(to_jsonb(stored) ORDER BY to_jsonb(stored)) "
                        f"FROM {table} AS stored"
                        for table in tables
                    )
                )
            )

        def auth_tables():
            return AUTH_TABLES & {
                name
                for (name,) in self.query(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
                )
            }

        def enum_definition():
            return self.query("""
                SELECT enumtypid, array_agg(enumlabel::text ORDER BY enumsortorder)
                FROM pg_enum WHERE enumtypid = 'public.userrole'::regtype
                GROUP BY enumtypid
            """)

        # setUp has already applied all migrations to a new database.
        self.assertEqual(auth_tables(), AUTH_TABLES)
        self.assertTrue(AUTH_TABLES <= SQLModel.metadata.tables.keys())
        command.check(self.config)
        command.downgrade(self.config, "0007")
        self.assertEqual(auth_tables(), set())
        asyncio.run(load_dataset(self.url, DATA))
        self.seed_users()
        self.save(
            ApiToken(
                name="legacy token", token_hash="test", scope="read", created_by=101
            )
        )
        self.query("""
            INSERT INTO workspace_receipts
                (branch_id, period, resource, quantity, source)
            VALUES ('390010', '2026-11', 'water', 10, '{"kind": "manual"}')
        """)
        data = existing_data()
        enum = enum_definition()
        self.assertEqual(enum[0][1], [role.value for role in UserRole])

        command.upgrade(self.config, "0008")
        self.assertEqual(auth_tables(), AUTH_TABLES)
        self.assertEqual(existing_data(), data)
        self.assertEqual(enum_definition(), enum)
        self.save(invitation(created_by=101), user_session())

        command.downgrade(self.config, "0007")
        self.assertEqual(auth_tables(), set())
        self.assertEqual(existing_data(), data)
        self.assertEqual(enum_definition(), enum)
        self.assertEqual(
            self.query("SELECT 'ops_manager'::userrole"), [("ops_manager",)]
        )

        command.upgrade(self.config, "head")
        self.assertEqual(auth_tables(), AUTH_TABLES)
        self.assertEqual(self.query("SELECT * FROM invitations"), [])
        self.assertEqual(self.query("SELECT * FROM user_sessions"), [])
        self.assertEqual(existing_data(), data)
        self.assertEqual(enum_definition(), enum)
        command.check(self.config)
