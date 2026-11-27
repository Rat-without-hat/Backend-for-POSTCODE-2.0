import assert from 'node:assert/strict';
import { test } from 'node:test';
import { utils, write } from 'xlsx';
import { branches, demoReceipts, evaluationFor } from '../src/demo';
import { parseSavedReceipts } from '../src/storage';
import { amountFor, overlayReceipts, paymentDifference, recordKey } from '../src/domain';
import { jsonTemplate, loadSheets, previewReceipts, validateReceipt } from '../src/importer';

test('imports the JSON template with UTF-8 BOM and source record positions', async () => {
  const file = new File(['\uFEFF', jsonTemplate], 'template.json');
  const [sheet] = await loadSheets(file);
  const preview = previewReceipts(sheet, file.name, branches);
  assert.deepEqual(preview.issues, []);
  assert.equal(preview.receipts.length, 2);
  assert.equal(preview.receipts[1].tariff, 60.48);
  assert.equal(preview.receipts[1].source.row, 2);
  assert.equal(preview.receipts[1].branchId, 'DEMO-MSK-01');
});

test('reports JSON duplicates, unknown fields and invalid values by record position', () => {
  const water = { branchId: '101000', period: '2026-11', resource: 'water', quantity: 0 };
  const preview = previewReceipts({ format: 'json', records: [
    water, { ...water, quantity: '18,2' },
    { ...water, branchId: '100000', resource: 'heat', quantity: -2 },
    { ...water, unexpected: 1 }, {}, null,
  ] }, 'sample.json', branches);
  assert.equal(preview.receipts[0].quantity, 0);
  assert.equal(preview.receipts[0].source.row, 1);
  assert.deepEqual(preview.issues.map(issue => issue.line), [2, 3, 4, 5, 6]);
  assert.match(preview.issues[0].message, /записью 1/);
  assert.match(preview.issues[1].message, /отделение.*объём/i);
  assert.match(preview.issues[2].message, /Неизвестное поле/);
});

test('requires an internal branch ID when several branches share a postal index', () => {
  const existing = branches[0];
  const added = { ...existing, id: '8aa99a70-dcc3-4eb3-b73a-fa69a432a580', address: 'ул. Почтовая, 1' };
  const catalog = [...branches, added];
  const values = { period: '2026-11', resource: 'water', quantity: 12 };
  const source = { kind: 'manual' } as const;

  const ambiguous = validateReceipt({ ...values, branch: added.index }, catalog, source);
  assert.equal(ambiguous.receipt, undefined);
  assert.match(ambiguous.errors.branch ?? '', /Укажите идентификатор отделения/);
  assert.equal(validateReceipt({ ...values, branch: added.id }, catalog, source).receipt?.branchId, added.id);
});

for (const bookType of ['xlsx', 'xls'] as const) {
  test('reads native date, zero and multiple sheets from ' + bookType.toUpperCase(), async () => {
    const workbook = utils.book_new();
    utils.book_append_sheet(workbook, utils.aoa_to_sheet([['Заметки']]), 'Инструкция');
    const worksheet = utils.aoa_to_sheet([
      ['branch_id', 'period_start', 'period_end', 'resource', 'quantity', 'unit', 'unit_price_rub'],
      ['DEMO-MSK-01', new Date(2026, 10, 1), new Date(2026, 11, 1), 'water', 0, 'm3', 60.48],
    ]);
    utils.book_append_sheet(workbook, worksheet, 'Учёт');
    const file = new File([write(workbook, { type: 'array', bookType })], 'resources.' + bookType);
    const sheets = await loadSheets(file);
    assert.equal(sheets.length, 2);
    const preview = previewReceipts(sheets[1], file.name, branches);
    assert.deepEqual(preview.issues, []);
    assert.equal(preview.receipts[0].period, '2026-11');
    assert.equal(preview.receipts[0].quantity, 0);
    assert.equal(preview.receipts[0].source.sheet, 'Учёт');
  });
}

test('does not import a truncated worksheet with an offset header', async () => {
  const workbook = utils.book_new();
  const sheet = utils.aoa_to_sheet([]);
  const rows = [['branch_id', 'period', 'resource', 'quantity'], ...Array.from({ length: 2000 }, () => ['101000', '2026-11', 'water', '12'])];
  utils.sheet_add_aoa(sheet, rows, { origin: 'A5' });
  sheet['!ref'] = 'A5:D2005';
  utils.book_append_sheet(workbook, sheet, 'Учёт');
  const file = new File([write(workbook, { type: 'array', bookType: 'xlsx' })], 'offset.xlsx');
  const [parsed] = await loadSheets(file);
  assert.throws(() => previewReceipts(parsed, file.name, branches), /Часть строк/);
});

test('reports Excel errors in optional receipt amounts instead of discarding them', async () => {
  const workbook = utils.book_new();
  const sheet = utils.aoa_to_sheet([
    ['branch_id', 'period', 'resource', 'quantity', 'tariff'],
    ['101000', '2026-11', 'water', 12, 0],
  ]);
  sheet.E2 = { t: 'e', v: 23, f: 'A1+#REF!' };
  utils.book_append_sheet(workbook, sheet, 'Учёт');
  const file = new File([write(workbook, { type: 'array', bookType: 'xlsx' })], 'errors.xlsx');
  const [parsed] = await loadSheets(file);
  const preview = previewReceipts(parsed, file.name, branches);
  assert.equal(preview.receipts.length, 0);
  assert.deepEqual(preview.issues, [{ line: 2, message: 'Ошибка Excel в столбцах: tariff.' }]);
});

test('rejects malformed local records', () => {
  assert.throws(() => parseSavedReceipts('[null]'), /Формат/);
  assert.throws(() => parseSavedReceipts('[{"period":"2026-13"}]'), /Формат/);
  assert.deepEqual(parseSavedReceipts(null), []);
  const row = validateReceipt({ branch: '101000', period: '2026-11', resource: 'water', quantity: 0 }, branches, { kind: 'manual' }).receipt;
  assert.ok(row);
  assert.equal(parseSavedReceipts(JSON.stringify([row]))[0].quantity, 0);
});

test('requires valid nonempty JSON arrays and rejects CSV input', async () => {
  await assert.rejects(loadSheets(new File(['{'], 'broken.json')), /формат JSON/);
  await assert.rejects(loadSheets(new File(['{}'], 'object.json')), /массив/);
  await assert.rejects(loadSheets(new File(['[]'], 'empty.json')), /массив/);
  await assert.rejects(loadSheets(new File(['value'], 'old.csv')), /JSON.*Excel/);
});

test('rejects a plain text file renamed to .xlsx', async () => {
  await assert.rejects(loadSheets(new File(['not an Excel workbook'], 'resources.xlsx')), /формату Excel/);
});

test('validates true calendar months, period boundaries and resource units', () => {
  const values = { branch: '101000', resource: 'вода', quantity: '1 234,5', tariff: '0,072', unit: 'л' };
  const source = { kind: 'manual' as const };
  const ok = validateReceipt({ ...values, start: '2026-02-01', end: '2026-03-01' }, branches, source);
  assert.equal(ok.receipt?.quantity, 1.2345);
  assert.equal(ok.receipt?.tariff, 72);
  assert.equal(ok.receipt && amountFor(ok.receipt), 88.88);
  assert.ok(validateReceipt({ ...values, period: '29.02.2026' }, branches, source).errors.period);
  assert.ok(validateReceipt({ ...values, start: '2026-02-02', end: '2026-03-01' }, branches, source).errors.period);
  assert.ok(validateReceipt({ ...values, period: '2026-02', unit: 'Гкал' }, branches, source).errors.unit);
});

test('replacing one fact invalidates its demo assessment only', () => {
  const row = demoReceipts.find(row => row.resource === 'electricity' && row.period === '2026-10')!;
  const next = { ...row, quantity: 0, source: { kind: 'manual' as const } };
  const merged = overlayReceipts(demoReceipts, [next]);
  assert.equal(merged.length, demoReceipts.length);
  assert.equal(merged.find(row => recordKey(row) === recordKey(next)), next);
  assert.ok(evaluationFor(row));
  assert.equal(evaluationFor(next), undefined);
});

test('payment calculation respects explicit zero and recognises price-only changes', () => {
  const prior = demoReceipts.find(row => row.resource === 'heat' && row.period === '2026-09')!;
  const current = demoReceipts.find(row => row.resource === 'heat' && row.period === '2026-10')!;
  assert.equal(amountFor({ ...current, amount: 0 }), 0);
  assert.equal(paymentDifference(current, prior)?.percent, 14);
  assert.equal(paymentDifference(current, prior)?.priceOnly, true);
  assert.equal(paymentDifference({ ...current, amount: 0 }, prior)?.priceOnly, false);
});
