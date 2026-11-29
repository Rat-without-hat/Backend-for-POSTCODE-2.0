export const resources = {
  electricity: { name: 'Электричество', unit: 'кВт·ч' },
  water: { name: 'Вода', unit: 'м³' },
  heat: { name: 'Тепло', unit: 'Гкал' },
  gas: { name: 'Газ', unit: 'м³' },
} as const;

export type Resource = keyof typeof resources;
export const displayResources = {
  ...resources,
  coal: { name: 'Уголь', unit: 'т' },
} as const;
export type DisplayResource = keyof typeof displayResources;
export type Branch = { id: string; index: string; city: string; address: string; area: number; hours: string; format: string; assigned: boolean; region?: string | null };
type ReadingValues = {
  branchId: string;
  period: string;
  quantity: number;
  tariff?: number;
  amount?: number;
};
export type Receipt = ReadingValues & {
  resource: Resource;
  source: { kind: 'demo' | 'manual' | 'file'; name?: string; sheet?: string; row?: number };
};
export type HistoricalReading = ReadingValues & {
  resource: DisplayResource;
  source: { kind: 'dataset' };
  amount: number;
  flagged: boolean;
};
export type DisplayReading = (Receipt & { matchedArchiveFlag?: true }) | HistoricalReading;

export type Recommendation = {
  id: string;
  branchId: string;
  category: string;
  reason: string;
  action: string;
  annualSaving: number;
  implementationCost: number;
  paybackMonths: number;
};
export type WorkspaceHistory = { receipts: HistoricalReading[]; recommendations: Recommendation[] };

export type Evaluation = {
  expected: number;
  low: number;
  high: number;
  peers: number;
  peersCount: number;
  status: 'fresh' | 'chronic' | 'check' | 'normal';
  hourly?: { afterClose: number; total: number; since: string };
};

export const statusLabels = {
  fresh: 'Превышение',
  chronic: 'Выше аналогов',
  check: 'Проверить',
  normal: 'В норме',
  flagged: 'Есть отметка',
  unflagged: 'Без отметки',
  unassessed: 'Без оценки',
  missing: 'Нет данных',
} as const;
export type Status = keyof typeof statusLabels;

export function archiveFlagFor(reading?: DisplayReading): boolean | undefined {
  if (reading?.source.kind === 'dataset' && 'flagged' in reading) return reading.flagged;
  return reading && 'matchedArchiveFlag' in reading ? reading.matchedArchiveFlag : undefined;
}

export function statusFor(reading?: DisplayReading, evaluation?: Evaluation): Status {
  if (!reading) return 'missing';
  const flagged = archiveFlagFor(reading);
  if (flagged !== undefined) return flagged ? 'flagged' : 'unflagged';
  return evaluation?.status ?? 'unassessed';
}

export const needsAttention = (status: Status) =>
  status === 'fresh' || status === 'chronic' || status === 'check' || status === 'flagged';

export const recordKey = ({ branchId, period, resource }: Pick<DisplayReading, 'branchId' | 'period' | 'resource'>) =>
  [branchId, period, resource].join('|');

export const number = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 4 }).format;
export const rubles = new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 2, minimumFractionDigits: 0 }).format;
const monthFormatter = new Intl.DateTimeFormat('ru-RU', { month: 'long', year: 'numeric', timeZone: 'UTC' });
const shortMonthFormatter = new Intl.DateTimeFormat('ru-RU', { month: 'short', timeZone: 'UTC' });
export const monthLabel = (period: string) => {
  const value = monthFormatter.format(new Date(period + '-01T00:00:00Z')).replace(/\sг\.$/u, '');
  return value[0].toUpperCase() + value.slice(1);
};
export const shortMonth = (period: string) => shortMonthFormatter.format(new Date(period + '-01T00:00:00Z')).replace('.', '');
export const monthOffset = (period: string, offset: number) => {
  const date = new Date(period + '-01T00:00:00Z');
  date.setUTCMonth(date.getUTCMonth() + offset);
  return date.toISOString().slice(0, 7);
};
export const validPeriod = (value: string) => /^(?:19\d{2}|20\d{2})-(?:0[1-9]|1[0-2])$/.test(value);
export const amountFor = (receipt: ReadingValues) => receipt.amount ?? (receipt.tariff === undefined ? undefined : Math.round(receipt.quantity * receipt.tariff * 100) / 100);
export const baseline = (evaluation: Evaluation) => evaluation.status === 'chronic' ? evaluation.peers : evaluation.expected;
export const deltaFor = (receipt: ReadingValues, evaluation: Evaluation) => receipt.quantity - baseline(evaluation);

export const sourceLabel = (source: DisplayReading['source']) => {
  if (source.kind === 'dataset') return 'Архив показаний аналитиков';
  if (source.kind === 'demo') return 'Учебная квитанция';
  if (source.kind === 'manual') return 'Ручной ввод';
  return [source.name, source.sheet, source.row === undefined ? undefined : (/\.json$/i.test(source.name ?? '') ? 'запись ' : 'строка ') + source.row].filter(Boolean).join(' · ');
};

export function overlayReceipts<T extends DisplayReading>(seeds: T[], saved: T[]) {
  const records = new Map(seeds.map(receipt => [recordKey(receipt), receipt]));
  for (const receipt of saved) records.set(recordKey(receipt), receipt);
  return [...records.values()];
}

export function overlayHistory(history: HistoricalReading[], saved: Receipt[]): DisplayReading[] {
  const readings = new Map<string, DisplayReading>(history.map(reading => [recordKey(reading), reading]));
  for (const receipt of saved) {
    const key = recordKey(receipt);
    const archived = readings.get(key);
    readings.set(key, archived?.quantity === receipt.quantity && archiveFlagFor(archived)
      ? { ...receipt, matchedArchiveFlag: true }
      : receipt);
  }
  return [...readings.values()];
}

export function paymentDifference(current: ReadingValues, previous: ReadingValues) {
  const total = amountFor(current);
  const prior = amountFor(previous);
  if (total === undefined || prior === undefined) return;
  const change = total - prior;
  // Use the billing amount as the authority, including possible fixed components.
  const canCompare = current.amount === undefined && previous.amount === undefined
    && current.tariff !== undefined && previous.tariff !== undefined;
  const priceOnly = canCompare && current.quantity === previous.quantity && current.tariff !== previous.tariff;
  return { total, prior, change, percent: prior > 0 ? Math.round(change / prior * 100) : null, priceOnly };
}
