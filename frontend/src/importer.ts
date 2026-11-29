import { monthOffset, recordKey, resources, validPeriod, type Branch, type Receipt, type Resource } from './domain';

type Cell = string | number | boolean | Date | null | undefined;
export type InputRow = { line: number; cells: Cell[]; errorColumns?: number[] };
export type ImportDocument =
  | { format: 'excel'; name: string; rows: InputRow[]; error?: string }
  | { format: 'json'; name?: never; records: unknown[] };
export type Issue = { line: number; message: string };
export type Preview = { receipts: Receipt[]; issues: Issue[]; rowCount: number };

const resourceAliases: Record<Resource, string[]> = {
  electricity: ['electricity', 'электричество', 'электроэнергия', 'электроэнергии', 'электро'],
  water: ['water', 'вода', 'водоснабжение', 'хвс'],
  heat: ['heat', 'тепло', 'отопление', 'теплоэнергия'],
  gas: ['gas', 'газ'],
};
const unitAliases: Record<Resource, string[]> = {
  electricity: ['квтч', 'kwh'],
  water: ['м3', 'm3', 'кубм'],
  heat: ['гкал', 'gcal'],
  gas: ['м3', 'm3', 'кубм'],
};
type Field = 'branch' | 'period' | 'start' | 'end' | 'resource' | 'quantity' | 'unit' | 'tariff' | 'amount';
const headings: Record<Field, readonly string[]> = {
  branch: ['branchid', 'branch_id', 'branch', 'index', 'индекс', 'индекс отделения', 'отделение', 'опс'],
  period: ['period', 'month', 'месяц', 'период', 'расчетный период'],
  start: ['period_start', 'начало периода'],
  end: ['period_end', 'конец периода'],
  resource: ['resource', 'ресурс'],
  quantity: ['quantity', 'volume', 'объем', 'потребление', 'расход'],
  unit: ['unit', 'ед', 'единица', 'единица измерения'],
  tariff: ['tariff', 'rate', 'unit_price_rub', 'тариф', 'цена за единицу'],
  amount: ['amount', 'amount_rub', 'payment', 'сумма', 'платеж', 'сумма к оплате'],
};

const normalized = (value: Cell) => String(value ?? '').trim().toLowerCase().replaceAll('ё', 'е').replace(/\s+/gu, ' ');
const compactUnit = (value: Cell) => normalized(value).replaceAll('³', '3').replace(/[^\p{L}\p{N}]/gu, '');
const present = (value: Cell) => value !== null && value !== undefined && String(value).trim() !== '';
const maxRows = 2000;

function decimal(value: Cell) {
  if (typeof value !== 'number' && typeof value !== 'string') return;
  const text = typeof value === 'string' ? value.trim() : '';
  const numeric = typeof value === 'number' ? value
    : /^(?:\d+|\d{1,3}(?:[ \u00A0\u202F]\d{3})+)(?:[.,]\d+)?$/u.test(text)
      ? Number(text.replace(/[ \u00A0\u202F]/gu, '').replace(',', '.')) : NaN;
  return Number.isFinite(numeric) && numeric >= 0 && numeric <= 1e12 ? numeric : undefined;
}

function isoDate(value: Cell) {
  if (value instanceof Date) {
    if (Number.isNaN(value.getTime())) return '';
    // Excel stores a calendar date; SheetJS represents it in the local time zone.
    return [value.getFullYear(), String(value.getMonth() + 1).padStart(2, '0'), String(value.getDate()).padStart(2, '0')].join('-');
  }
  const text = String(value ?? '').trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return '';
  const parsed = new Date(text + 'T00:00:00Z');
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === text ? text : '';
}

function parsePeriod(value: Cell) {
  const input = value instanceof Date ? isoDate(value) : String(value ?? '').trim();
  if (validPeriod(input)) return input;
  const date = isoDate(input);
  if (date && validPeriod(date.slice(0, 7))) return date.slice(0, 7);
  const monthFirst = /^(0[1-9]|1[0-2])[./-]((?:19|20)\d{2})$/.exec(input);
  if (monthFirst) return monthFirst[2] + '-' + monthFirst[1];
  const localDate = /^(\d{2})[./](\d{2})[./]((?:19|20)\d{2})$/.exec(input);
  if (localDate) return isoDate(localDate[3] + '-' + localDate[2] + '-' + localDate[1]).slice(0, 7);
  return '';
}

export function validateReceipt(input: Partial<Record<Field, Cell>>, branches: Branch[], source: Receipt['source']) {
  const errors: Partial<Record<Field, string>> = {};
  const branchKey = normalized(input.branch);
  const selectedBranch = source.kind === 'manual' ? branches.find(branch => branch.id === input.branch) : undefined;
  const [branch, otherMatch] = selectedBranch ? [selectedBranch]
    : branches.filter(branch => branch.id.toLowerCase() === branchKey || branch.index === branchKey);
  if (otherMatch) errors.branch = 'По этому значению найдено несколько отделений. Укажите уникальный ID отделения.';
  else if (!branch) errors.branch = 'Укажите существующее отделение.';

  const period = parsePeriod(input.period ?? input.start);
  if (!period) errors.period = 'Укажите месяц в формате ГГГГ-ММ.';
  else if (present(input.start) || present(input.end)) {
    if (isoDate(input.start) !== period + '-01' || isoDate(input.end) !== monthOffset(period, 1) + '-01') {
      errors.period = 'Границы должны охватывать один месяц. Конец периода укажите первым днём следующего месяца.';
    }
  }

  const resource = (Object.keys(resources) as Resource[]).find(key => resourceAliases[key].includes(normalized(input.resource)));
  if (!resource) errors.resource = 'Укажите электричество, воду, тепло или газ.';
  const unit = compactUnit(input.unit);
  const inLiters = (resource === 'water' || resource === 'gas') && ['л', 'l', 'литр', 'литры'].includes(unit);
  if (resource && present(input.unit) && !inLiters && !unitAliases[resource].includes(unit)) {
    errors.unit = 'Для этого ресурса используйте ' + resources[resource].unit + '.';
  }

  const rawQuantity = decimal(input.quantity);
  const rawTariff = decimal(input.tariff);
  const amount = decimal(input.amount);
  if (rawQuantity === undefined) errors.quantity = 'Укажите объём от 0 до 1 трлн.';
  if (present(input.tariff) && rawTariff === undefined) errors.tariff = 'Укажите тариф от 0 до 1 трлн.';
  if (present(input.amount) && amount === undefined) errors.amount = 'Укажите сумму от 0 до 1 трлн.';

  if (!branch || !resource || rawQuantity === undefined || Object.keys(errors).length) return { errors };
  const quantity = inLiters ? rawQuantity / 1000 : rawQuantity;
  const tariff = inLiters && rawTariff !== undefined ? rawTariff * 1000 : rawTariff;
  if (amount === undefined && tariff !== undefined && quantity * tariff > 1e12) {
    return { errors: { amount: 'Расчётная сумма превышает 1 трлн ₽.' } };
  }
  const receipt: Receipt = { branchId: branch.id, period, resource, quantity, tariff, amount, source };
  return { receipt, errors };
}

type ImportRow = { line: number } & ({ input: Partial<Record<Field, Cell>> } | { issue: string });

function excelRows(sheet: Extract<ImportDocument, { format: 'excel' }>): ImportRow[] {
  if (sheet.error) throw new Error(sheet.error);
  const filledRows = sheet.rows.filter(row => row.cells.some(present) || row.errorColumns?.length);
  const [header, ...dataRows] = filledRows;
  if (!header || !dataRows.length) throw new Error('В таблице должны быть заголовки и хотя бы одна строка данных.');

  const fields = new Map<Field, number>();
  header.cells.forEach((cell, index) => {
    const name = normalized(cell);
    for (const [field, aliases] of Object.entries(headings)) {
      if (!aliases.includes(name)) continue;
      if (fields.has(field as Field)) throw new Error('Колонка «' + name + '» встречается несколько раз.');
      fields.set(field as Field, index);
    }
  });
  const required: Field[] = ['branch', 'resource', 'quantity'];
  if (required.some(field => !fields.has(field)) || (!fields.has('period') && !(fields.has('start') && fields.has('end')))) {
    throw new Error('Нужны колонки «Индекс», «Период», «Ресурс» и «Объём». Скачайте шаблон или проверьте заголовки.');
  }
  if (fields.has('start') !== fields.has('end')) throw new Error('Для границ периода нужны обе колонки: начало и конец.');

  const lastHeading = header.cells.findLastIndex(present);
  return dataRows.map(row => {
    const brokenColumns = [...fields.values()].filter(index => row.errorColumns?.includes(index));
    if (brokenColumns.length) {
      return { line: row.line, issue: 'Ошибка Excel в столбцах: ' + brokenColumns.map(index => header.cells[index]).join(', ') + '.' };
    }
    if (row.cells.slice(lastHeading + 1).some(present)) {
      return { line: row.line, issue: 'У заполненных столбцов должны быть заголовки.' };
    }
    return { line: row.line, input: Object.fromEntries([...fields].map(([key, index]) => [key, row.cells[index]])) };
  });
}

const jsonFields = {
  branchId: 'branch', period: 'period', resource: 'resource', quantity: 'quantity',
  unit: 'unit', tariff: 'tariff', amount: 'amount',
} as const satisfies Record<string, Field>;

function jsonRow(value: unknown, index: number): ImportRow {
  const line = index + 1;
  if (value === null || typeof value !== 'object' || Array.isArray(value)) {
    return { line, issue: 'Запись должна быть JSON-объектом.' };
  }
  const input: Partial<Record<Field, Cell>> = {};
  for (const [name, cell] of Object.entries(value)) {
    if (!Object.hasOwn(jsonFields, name)) return { line, issue: 'Неизвестное поле «' + name + '».' };
    if (cell !== null && typeof cell !== 'string' && typeof cell !== 'number') {
      return { line, issue: 'Поле «' + name + '» должно содержать строку или число.' };
    }
    input[jsonFields[name as keyof typeof jsonFields]] = cell;
  }
  return { line, input };
}

export function previewReceipts(document: ImportDocument, fileName: string, branches: Branch[]): Preview {
  const dataRows = document.format === 'json' ? document.records.map(jsonRow) : excelRows(document);
  const receipts: Receipt[] = [];
  const issues: Issue[] = [];
  const seen = new Map<string, number>();
  for (const row of dataRows) {
    if ('issue' in row) {
      issues.push({ line: row.line, message: row.issue });
      continue;
    }
    const { receipt, errors } = validateReceipt(row.input, branches, { kind: 'file', name: fileName, sheet: document.name, row: row.line });
    if (!receipt) {
      issues.push({ line: row.line, message: Object.values(errors).join(' ') });
      continue;
    }
    const key = recordKey(receipt);
    const first = seen.get(key);
    if (first !== undefined) {
      issues.push({ line: row.line, message: 'Совпадает ' + (document.format === 'json' ? 'с записью ' : 'со строкой ') + first + ' по отделению, месяцу и ресурсу.' });
      continue;
    }
    seen.set(key, row.line);
    receipts.push(receipt);
  }
  return { receipts, issues, rowCount: dataRows.length };
}

export async function loadSheets(file: File): Promise<ImportDocument[]> {
  if (file.size > 5 * 1024 * 1024) throw new Error('Файл больше 5 МБ. Разделите его на несколько таблиц.');
  const extension = file.name.split('.').at(-1)?.toLowerCase();
  const bytes = await file.arrayBuffer();
  if (extension === 'json') {
    let records: unknown;
    try {
      records = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
    } catch {
      throw new Error('Проверьте формат JSON и убедитесь, что файл сохранён в UTF-8.');
    }
    if (!Array.isArray(records) || records.length < 1 || records.length > maxRows) {
      throw new Error('Файл JSON должен содержать массив от 1 до 2 000 записей.');
    }
    return [{ format: 'json', records }];
  }
  if (extension !== 'xlsx' && extension !== 'xls') throw new Error('Выберите файл JSON (.json) или Excel (.xlsx, .xls).');
  const signature = new Uint8Array(bytes, 0, Math.min(bytes.byteLength, 4));
  const zip = signature[0] === 0x50 && signature[1] === 0x4b;
  const ole = signature[0] === 0xd0 && signature[1] === 0xcf && signature[2] === 0x11 && signature[3] === 0xe0;
  if ((extension === 'xlsx' && !zip) || (extension === 'xls' && !ole)) throw new Error('Содержимое файла не соответствует формату Excel.');

  const xlsx = await import('xlsx');
  const workbook = xlsx.read(bytes, { type: 'array', cellDates: true, sheetRows: maxRows + 2, dense: true });
  return workbook.SheetNames.flatMap<ImportDocument>(name => {
    const worksheet = workbook.Sheets[name];
    if (!worksheet?.['!ref']) return [];
    const loadedArea = xlsx.utils.decode_range(worksheet['!ref']);
    const area = xlsx.utils.decode_range(worksheet['!fullref'] ?? worksheet['!ref']);
    if (area.e.r - area.s.r > maxRows || area.e.c - area.s.c >= 100) {
      return [{ format: 'excel', name, rows: [], error: 'Лист должен содержать не более 2 000 строк данных и 100 столбцов.' }];
    }
    if (loadedArea.e.r < area.e.r) {
      return [{ format: 'excel', name, rows: [], error: 'Часть строк не поместилась в предел чтения. Перенесите заголовки в начало листа.' }];
    }
    const values = xlsx.utils.sheet_to_json<Cell[]>(worksheet, { header: 1, raw: true, blankrows: true, defval: null });
    const rows = values.map((cells, index) => {
      const rowIndex = loadedArea.s.r + index;
      const errorColumns = worksheet['!data']?.[rowIndex]?.slice(loadedArea.s.c, loadedArea.e.c + 1)
        .flatMap((cell, column) => cell?.t === 'e' ? [column] : []);
      return { line: rowIndex + 1, cells, errorColumns };
    });
    return [{ format: 'excel', name, rows }];
  });
}

export function createJsonTemplate(branchId: string, period: string) {
  return JSON.stringify([
    { branchId, period, resource: 'electricity', quantity: 4300, unit: resources.electricity.unit, tariff: 7.24 },
    { branchId, period, resource: 'water', quantity: 21, unit: resources.water.unit, tariff: 60.48 },
  ], null, 2) + '\n';
}
