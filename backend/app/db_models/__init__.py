"""Импорт всех моделей — обязательно для Alembic autogenerate.

Alembic смотрит на SQLModel.metadata; если модель не импортирована,
она не попадёт в миграцию.
"""

from .base import CreatedAtMixin, SoftDeleteMixin, TimestampMixin
from .enums import (
    AnomalyType,
    AuditAction,
    BillStatus,
    ContractStatus,
    EnergyClass,
    FieldType,
    ImportStatus,
    JobStatus,
    MeterStatus,
    NotificationType,
    Recurrence,
    RecommendationStatus,
    ResourceType,
    SupplierType,
    TariffZone,
    UserRole,
)
from .references import (
    Norm,
    Region,
    RegionsClimate,
    Supplier,
    SupplierResource,
    Tariff,
    Unit,
)
from .ops import (
    Attachment,
    Equipment,
    Meter,
    OpsPassport,
    OpsResponsiblePerson,
    OpsResourceContract,
)
from .readings import ImportBatch, Reading, ReadingCharge
from .finance import Anomaly, Bill, Plan, VisitorTraffic
from .maintenance import MaintenanceJob, MaintenanceSchedule
from .users import ApiToken, ExternalId, User, UserOps, UserRegion
from .auth import Invitation, InvitationOps, InvitationRegion, UserSession
from .notifications import AuditLog, Notification
from .ai import (
    AIRecommendation,
    CustomFieldDefinition,
    Dictionary,
    DictionaryItem,
    Scenario,
)
from .workspace import WorkspaceBranch, WorkspaceReceipt, WorkspaceRevision

__all__ = [
    # Base
    "TimestampMixin",
    "CreatedAtMixin",
    "SoftDeleteMixin",
    # Enums
    "ResourceType",
    "TariffZone",
    "SupplierType",
    "MeterStatus",
    "JobStatus",
    "BillStatus",
    "RecommendationStatus",
    "EnergyClass",
    "UserRole",
    "ContractStatus",
    "NotificationType",
    "AnomalyType",
    "ImportStatus",
    "Recurrence",
    "FieldType",
    "AuditAction",
    # References
    "Region",
    "RegionsClimate",
    "Supplier",
    "SupplierResource",
    "Tariff",
    "Norm",
    "Unit",
    # Ops
    "OpsPassport",
    "OpsResponsiblePerson",
    "OpsResourceContract",
    "Equipment",
    "Meter",
    "Attachment",
    # Readings
    "ImportBatch",
    "Reading",
    "ReadingCharge",
    # Finance
    "VisitorTraffic",
    "Bill",
    "Plan",
    "Anomaly",
    # Maintenance
    "MaintenanceSchedule",
    "MaintenanceJob",
    # Users
    "User",
    "UserRegion",
    "UserOps",
    "ApiToken",
    "ExternalId",
    # Auth
    "Invitation",
    "InvitationOps",
    "InvitationRegion",
    "UserSession",
    # Notifications
    "Notification",
    "AuditLog",
    # AI
    "AIRecommendation",
    "Scenario",
    "Dictionary",
    "DictionaryItem",
    "CustomFieldDefinition",
    "WorkspaceBranch",
    "WorkspaceReceipt",
    "WorkspaceRevision",
]
