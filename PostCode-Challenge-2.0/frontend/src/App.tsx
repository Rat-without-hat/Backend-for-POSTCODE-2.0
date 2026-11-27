import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { ArrowRight, Building2, CheckCircle2, ChevronDown, CircleHelp, ClipboardList, FileText, MapPin, Plus, Search, Settings2, UserRound, X } from 'lucide-react';
import { Dialog, StatusPill } from './components';
import { demoPeriod, demoReceipts, evaluationFor } from './demo';
import { Dashboard, mainResources, PeriodSelect, ResourceDetail } from './Dashboard';
import { EntryDialog } from './EntryDialog';
import { amountFor, monthLabel, number, overlayReceipts, recordKey, resources, rubles, sourceLabel, type Branch, type Receipt, type Resource, type Status } from './domain';
import { apiMode, useWorkspace } from './useWorkspace';

type Scope = 'mine' | 'region';
type Page = 'overview' | 'journal' | 'help';
type Overlay = 'file' | 'manual' | 'profile' | 'settings' | 'detail' | null;

function getStatus(receipt?: Receipt): Status {
  return evaluationFor(receipt)?.status ?? (receipt ? 'unassessed' : 'missing');
}

function BranchList({ branches, period, search, filter, onSearch, onFilter, getReceipt, onOpen }: {
  branches: Branch[];
  period: string;
  search: string;
  filter: string;
  onSearch: (value: string) => void;
  onFilter: (value: string) => void;
  getReceipt: (branchId: string, period: string, resource: Resource) => Receipt | undefined;
  onOpen: (branchId: string) => void;
}) {
  const hasGas = branches.some(branch => getReceipt(branch.id, period, 'gas'));
  const columns = hasGas ? [...mainResources, 'gas' as const] : mainResources;
  const statuses = branches.map(branch => ({
    branch, statuses: columns.map(resource => getStatus(getReceipt(branch.id, period, resource))),
  }));
  const flagged = statuses.filter(({ statuses }) => statuses.some(status => ['fresh', 'chronic', 'check'].includes(status))).length;
  const visible = statuses.filter(({ branch, statuses }) => {
    const query = search.trim().toLocaleLowerCase('ru');
    return [branch.index, branch.address, branch.city].some(value => value.toLocaleLowerCase('ru').includes(query))
      && (filter === 'all' || (filter === 'alert' && statuses.some(status => ['fresh', 'chronic', 'check'].includes(status)))
        || (filter === 'normal' && statuses.every(status => status === 'normal' || status === 'missing') && statuses.includes('normal'))
        || (filter === 'unassessed' && statuses.some(status => status === 'unassessed'))
        || (filter === 'missing' && statuses.every(status => status === 'missing')));
  });
  return <section className="panel region-panel">
    <div className="region-heading"><div><div className="region-location"><MapPin size={15} aria-hidden="true" /> Москва</div>
      <h2>Отделения региона</h2>
      <p>{branches.length} отделений · {flagged} требуют внимания</p></div>
      <div className="region-filters">
        <label className="search-control"><Search size={18} aria-hidden="true" />
          <input id="region-search" placeholder="Индекс или адрес" aria-label="Поиск отделения" value={search} onChange={event => onSearch(event.target.value)} />
          {search && <button className="icon-button search-clear" type="button" aria-label="Очистить поиск" onClick={() => onSearch('')}><X size={15} /></button>}
        </label>
        <select aria-label="Статус отделения" value={filter} onChange={event => onFilter(event.target.value)}>
          <option value="all">Все статусы</option><option value="alert">Требует внимания</option><option value="normal">В норме</option><option value="unassessed">Без оценки</option><option value="missing">Нет данных</option>
        </select>
      </div>
    </div>
    {visible.length ? <div className="table-scroll"><table className="region-table">
      <thead><tr><th>Отделение</th>{columns.map(resource => <th key={resource}>{resources[resource].name}</th>)}<th><span className="sr-only">Действие</span></th></tr></thead>
      <tbody>{visible.map(({ branch, statuses }) => <tr key={branch.id}>
        <th scope="row"><button type="button" className="branch-link" id={'branch-' + branch.id} onClick={() => onOpen(branch.id)}>
          <strong>ОПС {branch.index}</strong><span>{branch.address}</span></button></th>
        {statuses.map((status, index) => <td key={columns[index]}><span className="mobile-table-label">{resources[columns[index]].name}</span><StatusPill status={status} /></td>)}
        <td className="region-open"><button className="icon-button" type="button" onClick={() => onOpen(branch.id)} aria-label={'Открыть ОПС ' + branch.index}><ArrowRight size={18} /></button></td>
      </tr>)}</tbody>
    </table></div> : <div className="empty-state"><Search size={28} /><h3>Отделения не найдены</h3><p>Проверьте индекс или измените фильтр.</p>
      <button className="button button--secondary" type="button" onClick={() => { onSearch(''); onFilter('all'); }}>Сбросить фильтры</button></div>}
  </section>;
}

function Journal({ branches, saved, onAdd, onDetails }: { branches: Branch[]; saved: Receipt[]; onAdd: () => void; onDetails: (row: Receipt) => void }) {
  const sorted = [...saved].sort((a, b) => b.period.localeCompare(a.period));
  return <section className="panel journal-panel">
    {!sorted.length ? <div className="empty-state"><ClipboardList size={31} /><h2>Журнал пока пуст</h2>
      <p>Здесь появятся импортированные таблицы и квитанции, введённые вручную.</p>
      <button type="button" className="button button--primary" onClick={onAdd}><Plus size={18} /> Добавить данные</button>
    </div> : <div className="table-scroll"><table>
      <thead><tr><th>Период</th><th>Отделение</th><th>Ресурс</th><th>Объём</th><th>Сумма</th><th>Источник</th></tr></thead>
      <tbody>{sorted.map(row => {
        const amount = amountFor(row);
        return <tr key={recordKey(row)}><td>{monthLabel(row.period)}</td><td>ОПС {branches.find(branch => branch.id === row.branchId)?.index ?? row.branchId}</td>
          <td>{resources[row.resource].name}</td><td>{number(row.quantity)} {resources[row.resource].unit}</td>
          <td>{amount === undefined ? '—' : rubles(amount)}</td>
          <td><button type="button" className="link-button source-link" onClick={() => onDetails(row)}>{sourceLabel(row.source)}</button></td></tr>;
      })}</tbody>
    </table></div>}
  </section>;
}

function Help() {
  return <section className="panel helpful">
    <div><FileText size={23} /><h2>Как добавить квитанцию</h2><p>Выберите «Добавить данные» → «Ввести вручную». Укажите отделение, расчётный месяц, ресурс и объём из квитанции. Тариф и сумму можно добавить, если они есть в документе.</p></div>
    <div><ClipboardList size={23} /><h2>Как подготовить файл</h2><p>Скачайте шаблон JSON из окна загрузки. Для каждой записи укажите отделение, период в формате ГГГГ-ММ, ресурс и объём. Перед сохранением проверьте предпросмотр и сообщения по строкам.</p></div>
    <div><CircleHelp size={23} /><h2>Проверка метода</h2><p>Откройте «Как рассчитано» на карточке ресурса, чтобы увидеть основание учебного сравнения. Результаты проверки метода появятся после подключения аналитики.</p></div>
  </section>;
}

const pages = [
  { id: 'overview', title: 'Обзор' },
  { id: 'journal', title: 'Журнал данных' },
  { id: 'help', title: 'Справка' },
] as const;
const pageTitles = {
  overview: 'Мониторинг ресурсов',
  journal: 'Журнал данных',
  help: 'Справка',
};
const scopes = [
  { id: 'mine', title: 'Мои отделения' },
  { id: 'region', title: 'Отделения региона' },
] as const;

export default function App() {
  const workspace = useWorkspace();
  const { branches, receipts: saved } = workspace;
  const assignedBranches = branches.filter(branch => branch.assigned);
  const [page, setPage] = useState<Page>('overview');
  const [scope, setScope] = useState<Scope>('mine');
  const [period, setPeriod] = useState(demoPeriod);
  const [mineBranch, setMineBranch] = useState('');
  const [regionBranch, setRegionBranch] = useState('');
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('all');
  const [overlay, setOverlay] = useState<Overlay>(null);
  const [entryResource, setEntryResource] = useState<Resource>('electricity');
  const [detailReceipt, setDetailReceipt] = useState<Receipt | null>(null);
  const [toast, setToast] = useState('');
  const [preferredResource, setPreferredResource] = useState<Resource>('electricity');
  const [dashboardVersion, setDashboardVersion] = useState(0);
  const tabRefs = useRef<Record<Scope, HTMLButtonElement | null>>({ mine: null, region: null });

  const merged = useMemo(() => {
    const branchIds = new Set(branches.map(branch => branch.id));
    return overlayReceipts(demoReceipts.filter(row => branchIds.has(row.branchId)), saved);
  }, [branches, saved]);
  const byKey = useMemo(() => new Map(merged.map(row => [recordKey(row), row])), [merged]);
  const periods = useMemo(() => [...new Set(merged.map(row => row.period))].sort((a, b) => b.localeCompare(a)), [merged]);
  const currentBranch = scope === 'mine'
    ? assignedBranches.find(branch => branch.id === mineBranch) ?? assignedBranches[0]
    : branches.find(branch => branch.id === regionBranch);
  const entryBranch = currentBranch ?? branches[0];
  const activePeriod = periods.includes(period) ? period : periods[0] ?? demoPeriod;

  useEffect(() => {
    if (!toast) return;
    const timeout = window.setTimeout(() => setToast(''), 6500);
    return () => window.clearTimeout(timeout);
  }, [toast]);

  function getReceipt(branchId: string, period: string, resource: Resource) {
    return byKey.get(recordKey({ branchId, period, resource }));
  }

  function chooseScope(next: Scope) {
    setScope(next);
    if (next === 'region') setRegionBranch('');
  }

  function handleTabKey(event: KeyboardEvent<HTMLButtonElement>, current: Scope) {
    let next: Scope;
    if (event.key === 'Home') next = 'mine';
    else if (event.key === 'End') next = 'region';
    else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') next = current === 'mine' ? 'region' : 'mine';
    else return;
    event.preventDefault();
    chooseScope(next);
    tabRefs.current[next]?.focus();
  }

  async function save(rows: Receipt[]) {
    if (!rows.length) return;
    await workspace.save(rows);
    const first = rows[0];
    const branch = branches.find(branch => branch.id === first.branchId);
    if (branch?.assigned) {
      setScope('mine');
      setMineBranch(first.branchId);
    } else {
      setScope('region');
      setRegionBranch(first.branchId);
    }
    setPreferredResource(first.resource);
    setDashboardVersion(version => version + 1);
    setPeriod(first.period);
    setPage('overview');
    setOverlay(null);
    setToast(rows.length === 1 ? 'Квитанция сохранена' : 'Записей сохранено: ' + rows.length);
    window.requestAnimationFrame(() => document.getElementById('page-title')?.focus());
  }

  function openRegion(branchId: string) {
    setRegionBranch(branchId);
    window.requestAnimationFrame(() => document.getElementById('region-back')?.focus());
  }

  function backToRegion() {
    setRegionBranch('');
    window.requestAnimationFrame(() => {
      (document.getElementById('branch-' + regionBranch) ?? document.getElementById('region-search'))?.focus();
    });
  }

  function openManual(resource: Resource = 'electricity') { setEntryResource(resource); setOverlay('manual'); }
  function openDetails(row: Receipt) { setDetailReceipt(row); setOverlay('detail'); }
  const closeOverlay = () => setOverlay(null);

  return <>
    <a className="skip-link" href="#main">К основному содержимому</a>
    <header className="site-header">
      <div className="site-header-inner">
        <button type="button" className="brand" onClick={() => setPage('overview')} aria-label="ЭнергоДозор, обзор">
          <span className="brand-mark" aria-hidden="true">Э</span>
          <span>ЭнергоДозор</span>
        </button>
        <nav aria-label="Основная навигация" className="top-nav">
          {pages.map(({ id, title }) => <button key={id} type="button" aria-current={page === id ? 'page' : undefined} onClick={() => setPage(id)}>{title}</button>)}
        </nav>
        <div className="header-actions">
          <button className="icon-button header-settings" type="button" aria-label="Настройки" onClick={() => setOverlay('settings')}><Settings2 size={20} /></button>
          <button className="profile-button" type="button" onClick={() => setOverlay('profile')} aria-label="Личный кабинет"><span className="avatar">АП</span><span className="profile-name">А. Пчелки</span><ChevronDown size={15} aria-hidden="true" /></button>
        </div>
      </div>
    </header>

    <main id="main" className="main">
      <div className="page-heading">
        <h1 id="page-title" tabIndex={-1}>{pageTitles[page]}</h1>
        {page !== 'help' && <button type="button" className="button button--primary primary-action" disabled={!entryBranch} onClick={() => setOverlay('file')}><Plus size={19} /> Добавить данные</button>}
      </div>
      {workspace.loading && <p className="message message--info" role="status">Загружаем серверные данные…</p>}
      {workspace.error && <div className="message message--error" role="alert">{workspace.error}{' '}
        <button className="link-button" type="button" onClick={workspace.reload}>Повторить</button>
      </div>}
      {page === 'overview' ? <>
        <div className="workspace-bar">
          <div className="scope-tabs" role="tablist" aria-label="Отделения">
            {scopes.map(({ id, title }) => <button key={id} type="button" role="tab" id={'tab-' + id}
              ref={node => { tabRefs.current[id] = node; }}
              aria-controls={'scope-' + id} aria-selected={scope === id} tabIndex={scope === id ? 0 : -1}
              onKeyDown={event => handleTabKey(event, id)} onClick={() => chooseScope(id)}>
              {title}
            </button>)}
          </div>
          <div className="workspace-controls">
            {scope === 'mine' && assignedBranches.length > 0 && <label className="branch-control"><Building2 size={17} aria-hidden="true" />
              <select aria-label="Моё отделение" value={currentBranch?.id ?? ''} onChange={event => setMineBranch(event.target.value)}>
                {assignedBranches.map(branch => <option value={branch.id} key={branch.id}>ОПС {branch.index}</option>)}
              </select></label>}
            <PeriodSelect periods={periods.length ? periods : [demoPeriod]} period={activePeriod} onChange={setPeriod} />
          </div>
        </div>

        {scopes.map(({ id }) => <div key={id} id={'scope-' + id} role="tabpanel" aria-labelledby={'tab-' + id} hidden={scope !== id} className="workspace-content">
          {scope === id && (currentBranch
            ? <Dashboard key={currentBranch.id + dashboardVersion} branch={currentBranch} period={activePeriod} getReceipt={getReceipt}
              onDetails={openDetails} onAdd={openManual} onBack={id === 'region' ? backToRegion : undefined} preferredResource={preferredResource} />
            : id === 'region'
              ? <BranchList branches={branches} period={activePeriod} search={search} filter={filter} onSearch={setSearch} onFilter={setFilter} getReceipt={getReceipt} onOpen={openRegion} />
              : <section className="panel empty-state"><h2>Нет закреплённых отделений</h2></section>)}
        </div>)}
      </> : page === 'journal' ? <Journal branches={branches} saved={saved} onAdd={() => entryBranch && setOverlay('file')} onDetails={openDetails} /> : <Help />}

      <footer className="footer"><span>{apiMode ? 'Записи хранятся в памяти сервера до его перезапуска' : 'Введённые записи хранятся в этом браузере'}</span>
        <button type="button" className="link-button" onClick={() => setPage('help')}>Справка <ArrowRight size={14} /></button></footer>
    </main>

    {(overlay === 'file' || overlay === 'manual') && entryBranch && <EntryDialog branches={branches} branch={entryBranch} period={activePeriod} records={merged} initialMode={overlay} initialResource={overlay === 'manual' ? entryResource : 'electricity'} onClose={closeOverlay} onSave={save}
      canSave={!apiMode || workspace.revision !== null} workspaceLoading={workspace.loading} onReload={workspace.reload} />}
    {overlay === 'detail' && detailReceipt && <ResourceDetail receipt={detailReceipt} evaluation={evaluationFor(detailReceipt)} onClose={closeOverlay} />}
    {overlay === 'profile' && <Dialog title="Личный кабинет" onClose={closeOverlay}>
      <div className="placeholder-content"><span className="placeholder-icon"><UserRound size={26} /></span><div><h3>А. Пчелки</h3><p>Учебная учётная запись · Руководитель отделения</p></div></div>
      <p className="message message--info">Корпоративный вход и управление профилем появятся после подключения авторизации.</p>
    </Dialog>}
    {overlay === 'settings' && <Dialog title="Настройки" onClose={closeOverlay}>
      <div className="placeholder-content"><span className="placeholder-icon"><Settings2 size={26} /></span><div><h3>Рабочее пространство</h3><p>Язык интерфейса · Русский</p></div></div>
      <p className="message message--info">Настройки доступа и уведомлений появятся после подключения учётных записей.</p>
    </Dialog>}
    <div className="toast-region" role="status" aria-live="polite">{toast && <div className="toast"><CheckCircle2 size={21} /> {toast}
      <button className="icon-button" type="button" aria-label="Скрыть сообщение" onClick={() => setToast('')}><X size={17} /></button></div>}</div>
  </>;
}
