import assert from 'node:assert/strict';
import test from 'node:test';
import { fetchBranches, fetchHistory } from '../src/api';
import { overlayHistory, recordKey, statusFor, type HistoricalReading, type Receipt } from '../src/domain';
import { validateSavedReceipts } from '../src/storage';

const archive: HistoricalReading = {
  branchId: '350020', period: '2026-11', resource: 'electricity', quantity: 2048.02, amount: 15595.28,
  source: { kind: 'dataset' }, flagged: true,
};
const coal: HistoricalReading = { ...archive, resource: 'coal', quantity: 1.13, amount: 5487, flagged: false };

test('preserves archive flags for unchanged readings only and retains coal history', () => {
  const saved: Receipt = {
    branchId: archive.branchId, period: archive.period, resource: 'electricity', quantity: 2051,
    source: { kind: 'manual' },
  };
  const receipts = overlayHistory([archive, coal], [saved]);
  assert.equal(statusFor(archive), 'flagged');
  assert.equal(statusFor(receipts.find(row => recordKey(row) === recordKey(saved))), 'unassessed');
  assert.equal(statusFor(receipts.find(row => row.resource === 'coal')), 'unflagged');
  const unchanged = { ...saved, quantity: archive.quantity };
  const withFlag = overlayHistory([archive], [unchanged])[0];
  assert.equal(statusFor(withFlag), 'flagged');
  assert.equal(withFlag.source.kind, 'manual');
  assert.equal('matchedArchiveFlag' in unchanged, false);
  assert.throws(() => validateSavedReceipts([coal]), /Формат сохранённых записей/);
});

test('loads the decimal area and validates server history independently from saved receipts', async t => {
  const branch = {
    id: '350020', index: '350020', city: 'Краснодар', address: 'Улица', area: 248.7,
    hours: '08:00–20:00', format: 'Городское', assigned: true, region: 'Краснодарский край',
  };
  const history = {
    receipts: [archive, coal],
    recommendations: [{
      id: 'REC-003', branchId: branch.id, category: 'Отопление', reason: 'Причина', action: 'Действие',
      annualSaving: 37552.62, implementationCost: 24000, paybackMonths: 7.7,
    }],
  };
  const server = t.mock.method(globalThis, 'fetch', async (path: string) =>
    Response.json(path.endsWith('/history') ? history : [branch]));
  const { signal } = new AbortController();
  assert.deepEqual(await fetchBranches(signal), [branch]);
  assert.deepEqual(await fetchHistory(signal), history);
  server.mock.mockImplementation(async () => Response.json({ ...history, receipts: [{ ...coal, flagged: 'false' }] }));
  await assert.rejects(() => fetchHistory(signal), /некорректную архивную историю/);
});
