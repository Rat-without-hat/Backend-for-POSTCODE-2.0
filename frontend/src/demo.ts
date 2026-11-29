import demoBranches from '../../shared/branches.json';
import { monthOffset, recordKey, type Branch, type DisplayReading, type Evaluation, type Receipt, type Resource } from './domain';

export const demoPeriod = '2026-10';
export const branches: Branch[] = demoBranches;

const primaryResources = ['electricity', 'water', 'heat'] as const;
const histories = [
  [3800, 3950, 3730, 4040, 4000, 5200],
  [19, 21, 20, 18, 22, 32],
  [18.4, 12.6, 11.5, 11.5, 18.4, 18.4],
];
const tariffs = [7.24, 60.48, 2110];
export const demoReceipts: Receipt[] = [];
const assessments = new Map<string, Evaluation>();

function addDemo(branch: Branch, resource: Resource, period: string, quantity: number, tariff: number, evaluation: Evaluation) {
  const receipt: Receipt = { branchId: branch.id, resource, period, quantity, tariff, source: { kind: 'demo' } };
  demoReceipts.push(receipt);
  assessments.set(recordKey(receipt), evaluation);
}

for (const [resourceIndex, resource] of primaryResources.entries()) {
  histories[resourceIndex].forEach((quantity, monthIndex) => {
    const expected = resource === 'heat' ? quantity : resource === 'water' ? 20 : 4000;
    const radius = resource === 'heat' ? 2.4 : resource === 'water' ? 4 : 400;
    const final = monthIndex === histories[resourceIndex].length - 1;
    addDemo(branches[0], resource, monthOffset(demoPeriod, monthIndex - 5), quantity,
      resource === 'heat' && final ? 2405.4 : tariffs[resourceIndex], {
        expected, low: Number((expected - radius).toFixed(1)), high: Number((expected + radius).toFixed(1)),
        peers: resource === 'electricity' ? 4080 : expected, peersCount: 12,
        status: final && resource !== 'heat' ? 'fresh' : 'normal',
        hourly: final && resource === 'electricity' ? { afterClose: 900, total: 1200, since: '14 октября' } : undefined,
      });
  });
}

for (const [branchIndex, branch] of branches.slice(1).entries()) {
  primaryResources.forEach((resource, resourceIndex) => {
    const chronic = branchIndex === 2 && resource === 'electricity';
    const check = branchIndex === 4 && resource === 'water';
    const ordinary = [3210 + branchIndex * 130, 18 + branchIndex, 15 + branchIndex * 2][resourceIndex];
    const quantity = chronic ? 4780 : check ? 30 : ordinary;
    const expected = chronic ? 4700 : ordinary;
    const size = resource === 'electricity' ? 350 : 3;
    addDemo(branch, resource, demoPeriod, quantity, tariffs[resourceIndex], {
      expected, low: expected - size, high: expected + size, peers: chronic ? 3600 : check ? 29 : expected,
      peersCount: 10, status: chronic ? 'chronic' : check ? 'check' : 'normal',
    });
  });
}

export function evaluationFor(receipt: DisplayReading | undefined) {
  return receipt?.source.kind === 'demo' ? assessments.get(recordKey(receipt)) : undefined;
}

export const checksByResource: Record<Resource, string[]> = {
  electricity: ['Проверить, что остаётся включённым после закрытия: вывеска, освещение, обогреватели.', 'Снять показания при закрытии и перед открытием два дня подряд.', 'Сверить расписание таймеров с режимом работы.'],
  water: ['Сверить показания вечером и утром, когда нет водоразбора.', 'Проверить краны и бачки на утечки.', 'Уточнить, менялся ли график уборки.'],
  heat: ['Измерить температуру в помещении утром и вечером.', 'Сверить настройки теплового узла.'],
  gas: ['Сверить объём из счёта с показаниями прибора и расчётным периодом.'],
};
