import { useEffect, useRef, useState } from 'react';
import { Activity, ArrowLeft, ArrowRight, Info } from 'lucide-react';
import { resourceIcons, StatusPill, Dialog } from './components';
import { checksByResource, evaluationFor } from './demo';
import { archiveFlagFor, baseline, deltaFor, displayResources, monthLabel, monthOffset, needsAttention, number, paymentDifference, rubles, shortMonth, sourceLabel, statusFor, type Branch, type DisplayReading, type DisplayResource, type Evaluation, type Recommendation, type Resource } from './domain';

export const mainResources: Resource[] = ['electricity', 'water', 'heat'];
const compactNumber = new Intl.NumberFormat('ru-RU', { notation: 'compact', maximumFractionDigits: 1 }).format;
type Lookup = (branchId: string, period: string, resource: DisplayResource) => DisplayReading | undefined;

function signed(value: number) {
  return (value > 0 ? '+' : '') + number(value);
}

export function PeriodSelect({ periods, period, onChange }: { periods: string[]; period: string; onChange: (value: string) => void }) {
  return <select className="period-control" aria-label="Расчётный период" value={period} onChange={event => onChange(event.target.value)}>
    {periods.map(month => <option key={month} value={month}>{monthLabel(month)}</option>)}
  </select>;
}

function ResourceCard({ resource, receipt, onDetails }: { resource: DisplayResource; receipt?: DisplayReading; onDetails: () => void }) {
  const { unit, name } = displayResources[resource];
  const evaluation = evaluationFor(receipt);
  const status = statusFor(receipt, evaluation);
  const delta = receipt && evaluation ? deltaFor(receipt, evaluation) : undefined;
  const expected = evaluation && baseline(evaluation);
  const percent = delta !== undefined && expected ? Math.round(delta / expected * 100) : undefined;
  const showPercent = percent !== undefined && percent !== 0;
  const action = evaluation ? 'Как рассчитано' : receipt ? 'Посмотреть источник' : 'Добавить квитанцию';
  const note = receipt?.source.kind === 'dataset' ? 'Месячный объём из архива'
    : status === 'flagged' ? 'Отметка из архива аналитиков'
      : receipt ? 'Ожидание пока не рассчитано' : 'За этот месяц нет данных';

  return <article className="resource-card">
    <div className="resource-body">
      <div className="resource-top">
        <h3>{name}</h3>
        <StatusPill status={status} />
      </div>
      <div className="resource-number">{receipt ? number(receipt.quantity) : '—'} <span>{unit}</span></div>
      <div className="resource-comparison">
        {expected === undefined ? <span>{note}</span>
          : <span>{status === 'chronic' ? 'Аналоги' : 'Ожидалось'} ≈ {number(expected)} {unit}</span>}
        {delta !== undefined && delta !== 0 && <span className={status === 'normal' ? 'resource-delta neutral' : 'resource-delta'}>
          {showPercent && <strong>{signed(percent)}% <span aria-hidden="true">·</span></strong>}
          <span>{signed(delta)} {unit}</span>
        </span>}
      </div>
    </div>
    {(receipt || resource !== 'coal') && <button type="button" className="resource-link" aria-label={action + ' · ' + name} onClick={onDetails}>
      {action} <ArrowRight size={15} aria-hidden="true" />
    </button>}
  </article>;
}

function ConsumptionChart({ branch, period, resource, getReceipt }: { branch: Branch; period: string; resource: DisplayResource; getReceipt: Lookup }) {
  const points = Array.from({ length: 6 }, (_, index) => {
    const date = monthOffset(period, index - 5);
    const receipt = getReceipt(branch.id, date, resource);
    const evaluation = evaluationFor(receipt);
    return { date, receipt, evaluation, status: statusFor(receipt, evaluation) };
  });
  const data = points.flatMap(({ receipt, evaluation }) => {
    return [...(receipt ? [receipt.quantity] : []), ...(evaluation ? [evaluation.low, evaluation.high] : [])];
  });
  const plot = useRef<SVGSVGElement>(null);
  const [width, setWidth] = useState(628);
  const hasData = data.length > 0;

  useEffect(() => {
    const element = plot.current;
    if (!element) return;
    const resize = (nextWidth: number) => setWidth(Math.max(220, Math.round(nextWidth)));
    resize(element.getBoundingClientRect().width);
    const observer = new ResizeObserver(([entry]) => resize(entry.contentRect.width));
    observer.observe(element);
    return () => observer.disconnect();
  }, [hasData]);

  if (!hasData) return <div className="chart-empty"><Activity size={23} /><p>За эти шесть месяцев нет данных по этому ресурсу.</p></div>;
  const max = Math.max(...data);
  const min = Math.min(...data);
  const scaleMagnitude = 10 ** Math.floor(Math.log10(Math.max(max * 0.35, max - min, 0.1) / 3));
  const step = Math.ceil(Math.max(max * 0.35, max - min, 0.1) / 3 / scaleMagnitude) * scaleMagnitude;
  const bottom = Math.max(0, (Math.ceil(min / step) - 1) * step);
  const top = Math.max((Math.floor(max / step) + 1) * step, bottom + 3 * step);
  const left = 64;
  const right = width - 23;
  const y = (value: number) => 144 - (value - bottom) / (top - bottom) * 126;
  const x = (index: number) => left + index * (right - left) / 5;
  const ticks = Array.from({ length: Math.round((top - bottom) / step) + 1 }, (_, index) => bottom + index * step);
  const line = (pick: (point: typeof points[number]) => number | undefined) => {
    let previous = false;
    return points.map((point, index) => {
      const value = pick(point);
      const command = value === undefined ? '' : (previous ? 'L' : 'M') + x(index) + ',' + y(value);
      previous = value !== undefined;
      return command;
    }).join(' ');
  };
  const bands: string[] = [];
  let run: { index: number; evaluation: Evaluation }[] = [];
  for (const [index, point] of [...points, null].entries()) {
    if (point?.evaluation) run.push({ index, evaluation: point.evaluation });
    else if (run.length) {
      if (run.length > 1) bands.push([...run.map(({ index, evaluation }) => x(index) + ',' + y(evaluation.high)),
        ...[...run].reverse().map(({ index, evaluation }) => x(index) + ',' + y(evaluation.low))].join(' '));
      run = [];
    }
  }
  return <>
    <svg ref={plot} className="chart" viewBox={'0 0 ' + width + ' 180'} role="img" aria-label={points.map(point =>
      shortMonth(point.date) + ': ' + (point.receipt ? number(point.receipt.quantity) + ' ' + displayResources[resource].unit : 'нет данных')
      + (point.status === 'flagged' ? ', есть отметка аналитиков' : '')).join(', ')}>
      {ticks.map(tick => <g key={tick}>
        <line x1={left} x2={right} y1={y(tick)} y2={y(tick)} className="chart-grid" />
        <text x={left - 12} y={y(tick) + 4} textAnchor="end">{Math.abs(tick) >= 1000 ? compactNumber(tick) : number(tick)}</text>
      </g>)}
      {bands.map(band => <polygon points={band} key={band} className="chart-band" />)}
      {points.map((point, index) => needsAttention(point.status) &&
        <line key={point.date} x1={x(index)} x2={x(index)} y1={18} y2={144} className="chart-signal" />)}
      {points.map(({ date, evaluation }, index) => {
        if (!evaluation || points[index - 1]?.evaluation || points[index + 1]?.evaluation) return null;
        return <g key={date}>
          <rect x={x(index) - 8} y={y(evaluation.high)} width={16}
            height={Math.max(1, y(evaluation.low) - y(evaluation.high))} className="chart-band" />
          <line x1={x(index) - 8} x2={x(index) + 8} y1={y(evaluation.expected)}
            y2={y(evaluation.expected)} className="chart-expected" />
        </g>;
      })}
      <path d={line(point => point.evaluation?.expected)} className="chart-expected" />
      <path d={line(point => point.receipt?.quantity)} className="chart-fact" />
      {points.map(({ date, receipt, status }, index) => <g key={date}>
        <text x={x(index)} y={168} textAnchor="middle">{shortMonth(date)}</text>
        {receipt && <circle cx={x(index)} cy={y(receipt.quantity)} r={4.6} className={needsAttention(status) ? 'chart-point chart-point--alert' : 'chart-point'}>
          <title>{monthLabel(date)} · {number(receipt.quantity)} {displayResources[resource].unit}{status === 'flagged' ? ' · Есть отметка аналитиков' : ''}</title>
        </circle>}
      </g>)}
    </svg>
    <div className="chart-legend"><span><i /> Факт</span>
      {points.some(point => point.evaluation) && <><span><i className="legend-expected" /> Ожидание по истории</span>
        <span><i className="legend-band" /> Обычный диапазон</span></>}
      {points.some(point => needsAttention(point.status)) && <span><i className="legend-marker" />
        {points.some(point => point.status === 'flagged') ? 'Месяц с отметкой аналитиков' : 'Месяц с отклонением'}</span>}
    </div>
  </>;
}

export function ResourceDetail({ receipt, evaluation, onClose }: { receipt: DisplayReading; evaluation?: Evaluation; onClose: () => void }) {
  const [showMethod, setShowMethod] = useState(false);
  const [checking, setChecking] = useState<Record<number, boolean>>(() => {
    try { return JSON.parse(localStorage.getItem('postcode.checklist.' + receipt.branchId + '.' + receipt.period + '.' + receipt.resource) ?? '{}'); }
    catch { return {}; }
  });
  const { unit, name } = displayResources[receipt.resource];
  const archived = receipt.source.kind === 'dataset';
  const flagged = archiveFlagFor(receipt);
  return <Dialog title={name + ' · ' + monthLabel(receipt.period)} onClose={onClose}>
    <div className="detail-content">
      <div className="detail-metric"><strong>{number(receipt.quantity)} <small>{unit}</small></strong>
        <StatusPill status={statusFor(receipt, evaluation)} /></div>
      <p className="muted">{sourceLabel(receipt.source)}</p>
      {receipt.tariff !== undefined && <p>Тариф: {rubles(receipt.tariff)}/{unit}</p>}
      {receipt.amount !== undefined && <p>{archived ? 'Расчётная стоимость' : 'Сумма по квитанции'} · {rubles(receipt.amount)}</p>}
      {evaluation && receipt.resource !== 'coal' && <>
        <dl className="detail-values">
          <div><dt>Ожидание по истории</dt><dd>≈ {number(evaluation.expected)} {unit}</dd></div>
          <div><dt>Обычный диапазон</dt><dd>{number(evaluation.low)}–{number(evaluation.high)} {unit}</dd></div>
          <div><dt>Ожидание по аналогам · {evaluation.peersCount} ОПС</dt><dd>≈ {number(evaluation.peers)} {unit}</dd></div>
          {evaluation.status !== 'normal' && <div><dt>Отклонение от {evaluation.status === 'chronic' ? 'аналогов' : 'своей истории'}</dt><dd>{signed(deltaFor(receipt, evaluation))} {unit}</dd></div>}
        </dl>
        <button className="link-button" type="button" aria-expanded={showMethod} onClick={() => setShowMethod(!showMethod)}>
          <Info size={17} /> {showMethod ? 'Скрыть основание сравнения' : 'На чём основано сравнение?'}
        </button>
        {showMethod && <p className="message message--info">Этот пример показывает сравнение с обычным диапазоном отделения и похожими ОПС. Показатели взяты из учебного набора. На превышение указывает выход за диапазон или устойчиво более высокий расход по сравнению с аналогами.</p>}
        {evaluation.hourly && <div className="message message--info"><strong>После закрытия</strong><p>{number(evaluation.hourly.afterClose)} из {number(evaluation.hourly.total)} {unit} превышения пришлись на закрытые часы. Рост начался примерно {evaluation.hourly.since}.</p></div>}
        {evaluation.status !== 'normal' && <div className="checklist">
          <h3>Что проверить</h3><p className="muted">Проверки помогут уточнить причину отклонения.</p>
          {checksByResource[receipt.resource].map((text, index) => <label key={text}><input type="checkbox" checked={Boolean(checking[index])}
            onChange={event => {
              const next = { ...checking, [index]: event.target.checked };
              setChecking(next);
              try { localStorage.setItem('postcode.checklist.' + receipt.branchId + '.' + receipt.period + '.' + receipt.resource, JSON.stringify(next)); }
              catch { /* The checklist remains usable for the current session. */ }
            }} />{text}</label>)}
        </div>}
      </>}
      {archived && <p className="message message--info">{flagged
        ? 'Аналитики отметили хотя бы одно показание за месяц. Объём складывается из показаний по всем тарифным зонам ресурса.'
        : 'В архиве за этот месяц нет отметки аномалии по этому ресурсу.'}</p>}
      {!archived && flagged && <p className="message message--info">Этот объём совпадает с архивным. Отметка взята из архива аналитиков.</p>}
      {!evaluation && !archived && !flagged && <p className="message message--info">Месячный расход сохранён. Для этой квитанции оценка перерасхода пока недоступна.</p>}
    </div>
  </Dialog>;
}

export function Dashboard({ branch, period, getReceipt, recommendations, onDetails, onAdd, onBack, preferredResource }: {
  branch: Branch;
  period: string;
  getReceipt: Lookup;
  recommendations: Recommendation[];
  onDetails: (row: DisplayReading) => void;
  onAdd: (resource?: Resource) => void;
  onBack?: () => void;
  preferredResource: Resource;
}) {
  const [chartResource, setChartResource] = useState<DisplayResource>(preferredResource);
  const optional: DisplayResource[] = ['gas', 'coal'];
  const recentPeriods = Array.from({ length: 6 }, (_, offset) => monthOffset(period, -offset));
  const visibleResources = [...mainResources, ...optional.filter(resource =>
    recentPeriods.some(month => getReceipt(branch.id, month, resource)))];
  const activeResource = visibleResources.includes(chartResource) ? chartResource : 'electricity';
  const readings = visibleResources.map(resource => ({ resource, receipt: getReceipt(branch.id, period, resource) }));
  const hasDemoEvaluations = readings.some(({ receipt }) => evaluationFor(receipt));
  const hasArchive = readings.some(({ receipt }) => archiveFlagFor(receipt) !== undefined);
  const alerts = readings.flatMap(({ receipt }) => {
    const evaluation = evaluationFor(receipt);
    return receipt && needsAttention(statusFor(receipt, evaluation)) ? [{ receipt, evaluation }] : [];
  });
  const payments = readings.flatMap(({ resource, receipt }) => {
    const prior = getReceipt(branch.id, recentPeriods[1], resource);
    if (!receipt || !prior) return [];
    const isArchive = receipt.source.kind === 'dataset';
    if (isArchive !== (prior.source.kind === 'dataset')) return [];
    const difference = paymentDifference(receipt, prior);
    return difference && difference.change !== 0
      ? [{ resource, difference, isArchive, consumptionIsNormal: evaluationFor(receipt)?.status === 'normal' }] : [];
  }).sort((a, b) => Number(b.difference.priceOnly) - Number(a.difference.priceOnly));
  const payment = payments[0];

  return <>
    {onBack && <button className="link-button back-link" id="region-back" type="button" onClick={onBack}><ArrowLeft size={17} /> К списку отделений</button>}
    <section className="branch-record" aria-label="Выбранное отделение">
      <div className="branch-summary">
        <h2>ОПС {branch.index}</h2>
        <p>{branch.city}, {branch.address}</p>
      </div>
      <dl className="branch-meta">
        <div><dt>Формат</dt><dd>{branch.format}</dd></div>
        <div><dt>Площадь</dt><dd>{number(branch.area)} м²</dd></div>
        <div><dt>Часы работы</dt><dd>{branch.hours}</dd></div>
      </dl>
    </section>

    <section className="section-block" aria-labelledby="resources-heading">
      <div className="section-heading"><h2 id="resources-heading">Расход ресурсов</h2>
        {hasDemoEvaluations && <span className="data-note">Учебные сравнения</span>}
        {hasArchive && <span className="data-note">Отметки из архива аналитиков</span>}
      </div>
      <div className={'resource-grid' + (visibleResources.length === 4 ? ' resource-grid--four' : '')}>
        {readings.map(({ resource, receipt }) =>
          <ResourceCard key={resource} resource={resource} receipt={receipt} onDetails={() => {
            if (receipt) onDetails(receipt);
            else if (resource !== 'coal') onAdd(resource);
          }} />)}
      </div>
    </section>

    <div className="dashboard-bottom">
      {payment && <section className="panel payment-panel" aria-labelledby="payment-heading">
        <h2 id="payment-heading">{payment.isArchive ? 'Расчётная стоимость' : 'Платёж'}</h2>
        <div className="payment-row">
          <p>{displayResources[payment.resource].name} · {payment.difference.priceOnly
            ? (payment.difference.change > 0 ? 'тариф вырос' : 'тариф снизился') + (payment.consumptionIsNormal ? ', объём в норме' : ', объём прежний')
            : 'к прошлому месяцу'}</p>
          <span className={payment.difference.change > 0 ? 'payment-change payment-change--increase' : 'payment-change'}>
            {payment.difference.percent ? signed(payment.difference.percent) + '%'
              : (payment.difference.change > 0 ? '+' : '') + rubles(payment.difference.change)}
          </span>
        </div>
      </section>}
      <section className="panel attention-panel" aria-labelledby="attention-heading">
        <h2 id="attention-heading">{hasArchive ? 'Отметки аналитиков' : 'Рекомендации'}</h2>
        {alerts.length ? alerts.map(({ receipt, evaluation }) => {
          const Icon = resourceIcons[receipt.resource];
          const message = !evaluation ? 'Есть отметка аналитиков за этот месяц'
            : evaluation.hourly
            ? number(evaluation.hourly.afterClose) + ' кВт·ч сверх ожидания после закрытия'
            : evaluation.status === 'chronic' ? 'Расход стабильно выше, чем у похожих отделений'
              : evaluation.status === 'check' ? 'Уточнить режим работы и исходные данные'
                : 'Сравнить с обычным расходом за месяц';
          return <button type="button" className="alert-row" key={receipt.resource} onClick={() => onDetails(receipt)}>
            <span className="alert-icon"><Icon size={18} aria-hidden="true" /></span>
            <span><strong>{displayResources[receipt.resource].name}</strong><small>{message}</small></span>
            <ArrowRight size={17} aria-hidden="true" />
          </button>;
        }) : <p className="attention-empty">{hasArchive
          ? 'За этот месяц в архиве нет отметок.'
          : hasDemoEvaluations ? 'По оценённым ресурсам отклонений нет.' : 'За этот месяц ещё нет оценок.'}</p>}
      </section>
      <section className="panel chart-panel">
        <div className="panel-heading">
          <div><h2>Динамика потребления</h2><p>Последние 6 месяцев · {displayResources[activeResource].unit}</p></div>
          <select aria-label="Ресурс на графике" value={activeResource} onChange={event => setChartResource(event.target.value as DisplayResource)}>
            {visibleResources.map(resource => <option value={resource} key={resource}>{displayResources[resource].name}</option>)}
          </select>
        </div>
        <ConsumptionChart branch={branch} period={period} resource={activeResource} getReceipt={getReceipt} />
      </section>
    </div>
    {recommendations.length > 0 && <section className="panel archive-recommendations" aria-labelledby="archive-recommendations-heading">
      <h2 id="archive-recommendations-heading">Рекомендации аналитиков по отделению</h2>
      {recommendations.map(item => <article key={item.id}>
        <h3>{item.category}</h3>
        <p>{item.reason}</p>
        <p><strong>Предлагаемое действие</strong> · {item.action}</p>
        <dl>
          <div><dt>Оценка экономии за год</dt><dd>{rubles(item.annualSaving)}</dd></div>
          <div><dt>Затраты на внедрение</dt><dd>{rubles(item.implementationCost)}</dd></div>
          <div><dt>Окупаемость, мес.</dt><dd>{number(item.paybackMonths)}</dd></div>
        </dl>
      </article>)}
    </section>}
  </>;
}
