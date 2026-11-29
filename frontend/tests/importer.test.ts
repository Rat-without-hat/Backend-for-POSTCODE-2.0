import assert from 'node:assert/strict';
import { test } from 'node:test';
import { utils, write } from 'xlsx';
import { branches, demoReceipts, evaluationFor } from '../src/demo';
import { parseSavedReceipts } from '../src/storage';
import { amountFor, overlayReceipts, paymentDifference, recordKey } from '../src/domain';
import { createJsonTemplate, loadSheets, previewReceipts, validateReceipt } from '../src/importer';

test('imports the selected branch and period from a JSON template with UTF-8 BOM', async () => {
  const branch = branches[1];
  const period = '2026-02';
  const file = new File(['\uFEFF', createJsonTemplate(branch.id, period)], 'template.json');
  const [sheet] = await loadSheets(file);
  const preview = previewReceipts(sheet, file.name, branches);
  assert.deepEqual(preview.issues, []);
  assert.equal(preview.receipts.length, 2);
  assert.equal(preview.receipts[1].tariff, 60.48);
  assert.equal(preview.receipts[1].source.row, 2);
  assert.equal(preview.receipts[1].branchId, branch.id);
  assert.equal(preview.receipts[1].period, period);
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

test('rejects shared postal indexes in imports and accepts an explicit branch ID', () => {
  const [first, second] = branches;
  const catalog = [first, { ...second, index: first.index }];
  const water = { branchId: first.index, period: '2026-11', resource: 'water', quantity: 0 };
  const json = previewReceipts({ format: 'json', records: [
    water, { ...water, branchId: second.id.toLowerCase() },
  ] }, 'sample.json', catalog);
  assert.deepEqual(json.receipts.map(row => row.branchId), [second.id]);
  assert.equal(json.issues[0]?.line, 1);
  assert.match(json.issues[0].message, /несколько отделений.*ID/);

  const excel = previewReceipts({ format: 'excel', name: 'Учёт', rows: [
    { line: 1, cells: ['branch_id', 'period', 'resource', 'quantity'] },
    { line: 2, cells: [first.index, water.period, water.resource, water.quantity] },
  ] }, 'sample.xlsx', catalog);
  assert.deepEqual(excel.receipts, []);
  assert.equal(excel.issues[0]?.line, 2);
  assert.match(excel.issues[0].message, /несколько отделений.*ID/);
});

test('keeps the exact branch selected in the manual form when its ID matches another postal index', () => {
  const [first, second] = branches;
  const selected = { ...second, id: first.index };
  const result = validateReceipt(
    { branch: selected.id, period: '2026-11', resource: 'water', quantity: 0 },
    [first, selected], { kind: 'manual' },
  );
  assert.deepEqual(result.errors, {});
  assert.equal(result.receipt?.branchId, selected.id);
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

test('accepts the branchId heading in the analysts’ Excel export', async () => {
  const workbook = utils.book_new();
  const branch = { ...branches[0], id: '350020', index: '350020' };
  const sheet = utils.aoa_to_sheet([
    ['branchId', 'period', 'resource', 'quantity', 'unit', 'tariff', 'amount'],
    [branch.id, '2026-11', 'electricity', 2048.02, 'кВт·ч', 7.614808, 15595.28],
  ]);
  utils.book_append_sheet(workbook, sheet, 'Import');
  const file = new File([write(workbook, { type: 'array', bookType: 'xlsx' })], 'import_2026_11.xlsx');
  const [parsed] = await loadSheets(file);
  const preview = previewReceipts(parsed, file.name, [branch]);
  assert.deepEqual(preview.issues, []);
  assert.equal(preview.receipts[0]?.branchId, branch.id);
  assert.equal(preview.receipts[0]?.amount, 15595.28);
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
