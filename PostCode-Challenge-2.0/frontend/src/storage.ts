import { resources, validPeriod, type Receipt } from './domain';

export const receiptStorageKey = 'postcode.receipts.v1';

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isQuantity(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0;
}

export function validateSavedReceipts(decoded: unknown): Receipt[] {
  if (!Array.isArray(decoded) || decoded.some(row => !isRecord(row)
    || typeof row.branchId !== 'string' || row.branchId.length === 0
    || typeof row.period !== 'string' || !validPeriod(row.period)
    || typeof row.resource !== 'string' || !Object.hasOwn(resources, row.resource)
    || !isQuantity(row.quantity) || (row.tariff !== undefined && !isQuantity(row.tariff))
    || (row.amount !== undefined && !isQuantity(row.amount))
    || !isRecord(row.source) || (row.source.kind !== 'manual' && row.source.kind !== 'file')
    || (row.source.kind === 'file' && (typeof row.source.name !== 'string' || !Number.isSafeInteger(row.source.row)
      || (row.source.sheet !== undefined && typeof row.source.sheet !== 'string'))))) {
    throw new Error('Формат сохранённых записей не распознан.');
  }
  return decoded as Receipt[];
}

export function parseSavedReceipts(serialized: string | null): Receipt[] {
  return serialized === null ? [] : validateSavedReceipts(JSON.parse(serialized));
}

export function loadSavedReceipts() {
  return parseSavedReceipts(localStorage.getItem(receiptStorageKey));
}

export function persistReceipts(receipts: Receipt[]) {
  localStorage.setItem(receiptStorageKey, JSON.stringify(receipts));
}
