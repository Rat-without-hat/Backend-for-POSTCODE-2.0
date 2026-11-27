export const resources = {
  electricity: { name: 'Электричество', unit: 'кВт·ч' },
  water: { name: 'Вода', unit: 'м³' },
  heat: { name: 'Тепло', unit: 'Гкал' },
  gas: { name: 'Газ', unit: 'м³' },
} as const;

export type Resource = keyof typeof resources;
export type Branch = {
  id: string;
  index: string;
  region: string;
  city: string;
  address: string;
  area: number;
  floors: number;
  hours: string;
  format: string;
  assigned: boolean;
};
export type Receipt = {
  branchId: string;
  period: string;
  resource: Resource;
  quantity: number;
  tariff?: number;
  amount?: number;
  source: { kind: 'demo' | 'manual' | 'file'; name?: string; sheet?: string; row?: number };
};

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
  unassessed: 'Без оценки',
  missing: 'Нет данных',
} as const;
export type Status = keyof typeof statusLabels;

export const recordKey = ({ branchId, period, resource }: Pick<Receipt, 'branchId' | 'period' | 'resource'>) =>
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
export const amountFor = (receipt: Receipt) => receipt.amount ?? (receipt.tariff === undefined ? undefined : Math.round(receipt.quantity * receipt.tariff * 100) / 100);
export const baseline = (evaluation: Evaluation) => evaluation.status === 'chronic' ? evaluation.peers : evaluation.expected;
export const deltaFor = (receipt: Receipt, evaluation: Evaluation) => receipt.quantity - baseline(evaluation);

export const sourceLabel = (source: Receipt['source']) => {
  if (source.kind === 'demo') return 'Учебная квитанция';
  if (source.kind === 'manual') return 'Ручной ввод';
  return [source.name, source.sheet, source.row === undefined ? undefined : (/\.json$/i.test(source.name ?? '') ? 'запись ' : 'строка ') + source.row].filter(Boolean).join(' · ');
};

export function overlayReceipts(seeds: Receipt[], saved: Receipt[]) {
  const records = new Map(seeds.map(receipt => [recordKey(receipt), receipt]));
  for (const receipt of saved) records.set(recordKey(receipt), receipt);
  return [...records.values()];
}

export function paymentDifference(current: Receipt, previous: Receipt) {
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
