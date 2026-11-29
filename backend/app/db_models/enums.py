"""Python StrEnum — мапятся в PostgreSQL ENUM через Alembic.

Важно: значения должны быть БЕЗ лишних пробелов, иначе Alembic
сгенерирует ENUM с неправильными значениями.
"""

from enum import StrEnum


class ResourceType(StrEnum):
    ELECTRICITY = "electricity"
    HEAT = "heat"
    WATER_COLD = "water_cold"
    WATER_HOT = "water_hot"
    WATER_DRAIN = "water_drain"
    GAS_NETWORK = "gas_network"
    GAS_BALLOON = "gas_balloon"
    COAL = "coal"
    DIESEL = "diesel"
    WOOD = "wood"
    WASTE_SOLID = "waste_solid"
    WASTE_LIQUID = "waste_liquid"


class TariffZone(StrEnum):
    SINGLE = "single"
    T1 = "t1"
    T2 = "t2"
    PEAK = "peak"
    SEMIPEAK = "semipeak"


class SupplierType(StrEnum):
    RESOURCE_SUPPLIER = "resource_supplier"
    CONTRACTOR = "contractor"


class MeterStatus(StrEnum):
    ACTIVE = "active"
    VERIFICATION_OVERDUE = "verification_overdue"
    ABSENT = "absent"


class JobStatus(StrEnum):
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class BillStatus(StrEnum):
    PAID = "paid"
    PENDING_REVIEW = "pending_review"
    DISCREPANCY = "discrepancy"


class RecommendationStatus(StrEnum):
    NEW = "new"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    REJECTED = "rejected"


class EnergyClass(StrEnum):
    A_PLUS_PLUS = "A++"
    A_PLUS = "A+"
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    E = "E"
    F = "F"
    G = "G"


class UserRole(StrEnum):
    OPS_EMPLOYEE = "ops_employee"
    OPS_MANAGER = "ops_manager"
    MAINTENANCE_SERVICE = "maintenance_service"
    REGIONAL_MANAGER = "regional_manager"
    ADMIN = "admin"


class ContractStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    TERMINATED = "terminated"


class NotificationType(StrEnum):
    VERIFICATION_OVERDUE = "verification_overdue"
    ANOMALY_DETECTED = "anomaly_detected"
    JOB_DUE = "job_due"
    BILL_DISCREPANCY = "bill_discrepancy"
    NEW_RECOMMENDATION = "new_recommendation"
    TARIFF_CHANGED = "tariff_changed"
    IMPORT_FAILED = "import_failed"
    CONTRACT_EXPIRING = "contract_expiring"


class AnomalyType(StrEnum):
    CONSUMPTION_SPIKE = "consumption_spike"
    CONSUMPTION_DROP = "consumption_drop"
    TEMPERATURE_VIOLATION = "temperature_violation"
    OVERCONSUMPTION = "overconsumption"
    METER_MALFUNCTION = "meter_malfunction"
    NIGHT_DAY_SWAP = "night_day_swap"


class ImportStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class Recurrence(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    YEARLY = "yearly"


class FieldType(StrEnum):
    STRING = "string"
    NUMBER = "number"
    DATE = "date"
    BOOLEAN = "boolean"
    SELECT = "select"


class AuditAction(StrEnum):
    INSERT = "INSERT"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
