from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

MAX_BATCH_SIZE = 2_000
MAX_VALUE = 10**12

Resource = Literal["electricity", "water", "heat", "gas"]
ReceiptKey = tuple[str, str, Resource]
Quantity = Annotated[float, Field(strict=True, ge=0, le=MAX_VALUE, allow_inf_nan=False)]
# A tariff per litre is multiplied by 1,000 when the importer normalizes to m³.
Tariff = Annotated[float, Field(strict=True, ge=0, le=MAX_VALUE * 1_000, allow_inf_nan=False)]
BranchText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1)
]
PositiveInteger = Annotated[int, Field(strict=True, gt=0)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class BranchCreate(Model):
    """Required fields supplied by the caller to create a branch."""

    index: Annotated[str, Field(pattern=r"^[0-9]{6}$")]
    region: BranchText
    city: BranchText
    address: BranchText
    area: PositiveInteger
    floors: PositiveInteger
    hours: BranchText
    format: BranchText


class Branch(BranchCreate):
    """Stored branch with its internal identifier and assignment flag."""

    id: str
    assigned: bool

    @property
    def location_key(self) -> tuple[str, str, str, str]:
        """Return the fields that jointly identify a branch location."""
        return self.index, self.region, self.city, self.address


class ManualSource(Model):
    kind: Literal["manual"]


class FileSource(Model):
    kind: Literal["file"]
    name: Annotated[str, Field(min_length=1, max_length=255)]
    sheet: Annotated[str, Field(min_length=1, max_length=255)] | None = None
    row: Annotated[int, Field(strict=True, ge=1, le=5 * 1024 * 1024 + 1)]


Source = Annotated[ManualSource | FileSource, Field(discriminator="kind")]


class Receipt(Model):
    branchId: Annotated[str, Field(min_length=1, max_length=128)]
    period: Annotated[str, Field(pattern=r"^(?:19[0-9]{2}|20[0-9]{2})-(?:0[1-9]|1[0-2])$")]
    resource: Resource
    quantity: Quantity
    tariff: Tariff | None = None
    amount: Quantity | None = None
    source: Source

    @property
    def key(self) -> ReceiptKey:
        return self.branchId, self.period, self.resource

    @model_validator(mode="after")
    def validate_calculated_amount(self) -> Self:
        if self.amount is None and self.tariff is not None and self.quantity * self.tariff > MAX_VALUE:
            raise ValueError("Расчётная сумма превышает допустимое значение.")
        return self


class ReceiptBatch(Model):
    expectedRevision: UUID
    receipts: Annotated[tuple[Receipt, ...], Field(min_length=1, max_length=MAX_BATCH_SIZE)]

    @model_validator(mode="after")
    def validate_unique_keys(self) -> Self:
        if len({receipt.key for receipt in self.receipts}) != len(self.receipts):
            raise ValueError("В пакете повторяются отделение, период и ресурс.")
        return self


class ReceiptSnapshot(Model):
    revision: UUID
    receipts: tuple[Receipt, ...]


class ValidationIssue(Model):
    path: tuple[str | int, ...]
    type: str
    message: str


class ErrorDetail(Model):
    code: str
    message: str
    issues: tuple[ValidationIssue, ...] = ()


class ApiError(Model):
    detail: ErrorDetail
