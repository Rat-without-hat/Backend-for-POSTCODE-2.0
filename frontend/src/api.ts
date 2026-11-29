import { displayResources, validPeriod, type Branch, type HistoricalReading, type Receipt, type Recommendation, type WorkspaceHistory } from './domain';
import { validateSavedReceipts } from './storage';

type ReceiptSnapshot = {
  revision: string;
  receipts: Receipt[];
};

export class ReceiptApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

async function request(path: string, init: RequestInit = {}): Promise<unknown> {
  const timeout = AbortSignal.timeout(10000);
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
  let response: Response;
  try {
    response = await fetch('/api/' + path, { ...init, signal, cache: 'no-store' });
  } catch {
    throw new ReceiptApiError('Нет ответа от сервера. Проверьте, что FastAPI запущен, и повторите попытку.', 0);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = isRecord(body) && isRecord(body.detail) ? body.detail : null;
    const message = detail && typeof detail.message === 'string' ? detail.message : 'Не удалось выполнить запрос к серверу.';
    throw new ReceiptApiError(message, response.status);
  }
  return body;
}

function readSnapshot(body: unknown): ReceiptSnapshot {
  if (!isRecord(body) || typeof body.revision !== 'string' || !body.revision) {
    throw new Error('Сервер вернул некорректную версию квитанций.');
  }
  return { revision: body.revision, receipts: validateSavedReceipts(body.receipts) };
}

function isBranch(value: unknown): value is Branch {
  return isRecord(value) && typeof value.id === 'string' && value.id.length > 0
    && typeof value.index === 'string' && /^[0-9]{6}$/.test(value.index)
    && typeof value.city === 'string' && typeof value.address === 'string'
    && typeof value.hours === 'string' && typeof value.format === 'string'
    && typeof value.assigned === 'boolean' && typeof value.area === 'number'
    && Number.isFinite(value.area) && value.area > 0
    && (value.region == null || typeof value.region === 'string');
}

function isNonnegativeNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0;
}

function isHistoricalReading(value: unknown): value is HistoricalReading {
  return isRecord(value) && typeof value.branchId === 'string' && value.branchId.length > 0
    && typeof value.period === 'string' && validPeriod(value.period)
    && typeof value.resource === 'string' && Object.hasOwn(displayResources, value.resource)
    && isNonnegativeNumber(value.quantity) && isNonnegativeNumber(value.amount)
    && isRecord(value.source) && value.source.kind === 'dataset' && typeof value.flagged === 'boolean';
}

function isRecommendation(value: unknown): value is Recommendation {
  return isRecord(value) && typeof value.id === 'string' && typeof value.branchId === 'string'
    && typeof value.category === 'string' && typeof value.reason === 'string' && typeof value.action === 'string'
    && isNonnegativeNumber(value.annualSaving) && isNonnegativeNumber(value.implementationCost)
    && isNonnegativeNumber(value.paybackMonths);
}

export async function fetchBranches(signal: AbortSignal): Promise<Branch[]> {
  const body = await request('branches', { signal });
  if (!Array.isArray(body) || !body.every(isBranch)) throw new Error('Сервер вернул некорректный список отделений.');
  return body;
}

export async function fetchHistory(signal: AbortSignal): Promise<WorkspaceHistory> {
  const body = await request('history', { signal });
  if (!isRecord(body) || !Array.isArray(body.receipts) || !body.receipts.every(isHistoricalReading)
    || !Array.isArray(body.recommendations) || !body.recommendations.every(isRecommendation)) {
    throw new Error('Сервер вернул некорректную архивную историю.');
  }
  return { receipts: body.receipts, recommendations: body.recommendations };
}

export async function fetchReceipts(signal?: AbortSignal): Promise<ReceiptSnapshot> {
  return readSnapshot(await request('receipts', { signal }));
}

export async function saveReceipts(rows: Receipt[], expectedRevision: string): Promise<ReceiptSnapshot> {
  return readSnapshot(await request('receipts/batch', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ expectedRevision, receipts: rows }),
  }));
}
