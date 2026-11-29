import { useRef, useState, type FormEvent } from 'react';
import { ArrowRight, CheckCircle2, Download, FileSpreadsheet, PencilLine, UploadCloud } from 'lucide-react';
import { Dialog } from './components';
import { ReceiptApiError } from './api';
import { displayResources, monthLabel, number, recordKey, resources, rubles, type Branch, type DisplayReading, type Receipt, type Resource } from './domain';
import { createJsonTemplate, loadSheets, previewReceipts, validateReceipt, type ImportDocument, type Preview } from './importer';

type EntryMode = 'file' | 'manual';
type Props = {
  branches: Branch[];
  branch: Branch;
  period: string;
  records: DisplayReading[];
  initialMode: EntryMode;
  initialResource: Resource;
  onClose: () => void;
  onSave: (rows: Receipt[]) => Promise<void>;
  canSave: boolean;
  workspaceLoading: boolean;
  onReload: () => void;
};
const resolveError = (error: unknown) => error instanceof Error ? error.message : 'Не удалось прочитать таблицу.';

function downloadTemplate(branchId: string, period: string) {
  const url = URL.createObjectURL(new Blob([createJsonTemplate(branchId, period)], { type: 'application/json;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'postcode-шаблон.json';
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function receiptValues(row: DisplayReading) {
  return [
    number(row.quantity) + ' ' + displayResources[row.resource].unit,
    row.tariff === undefined ? '' : 'тариф ' + rubles(row.tariff),
    row.amount === undefined ? '' : 'сумма ' + rubles(row.amount),
  ].filter(Boolean).join(' · ');
}

export function EntryDialog({
  branches, branch, period, records, initialMode, initialResource, onClose, onSave, canSave, workspaceLoading, onReload,
}: Props) {
  const [mode, setMode] = useState<EntryMode>(initialMode);
  const [fields, setFields] = useState({ branch: branch.id, period, resource: initialResource, quantity: '', tariff: '', amount: '' });
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<keyof typeof fields, string>>>({});
  const [pending, setPending] = useState<Receipt | null>(null);
  const [fileName, setFileName] = useState('');
  const [sheets, setSheets] = useState<ImportDocument[]>([]);
  const [sheetIndex, setSheetIndex] = useState(0);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [reviewInvalidated, setReviewInvalidated] = useState(false);
  const [fileError, setFileError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [dragging, setDragging] = useState(false);
  const sequence = useRef(0);
  const fileInput = useRef<HTMLInputElement>(null);
  const recordsByKey = new Map(records.map(row => [recordKey(row), row]));

  function chooseMode(next: EntryMode) {
    setMode(next);
    setSaveError('');
  }

  function showSheet(sheet: ImportDocument, name: string) {
    setPreview(null);
    setReviewInvalidated(false);
    setFileError('');
    try {
      setPreview(previewReceipts(sheet, name, branches));
    } catch (error) {
      setFileError(resolveError(error));
    }
  }

  async function openFile(file?: File) {
    if (!file || savingRef.current) return;
    const request = ++sequence.current;
    setFileName(file.name);
    setPreview(null);
    setReviewInvalidated(false);
    setSheets([]);
    setSheetIndex(0);
    setFileError('');
    setSaveError('');
    setLoading(true);
    try {
      const sheets = await loadSheets(file);
      if (sequence.current !== request) return;
      if (!sheets.length) throw new Error('В книге нет листов с данными.');
      setSheets(sheets);
      showSheet(sheets[0], file.name);
    } catch (error) {
      if (sequence.current === request) setFileError(resolveError(error));
    } finally {
      if (sequence.current === request) setLoading(false);
    }
  }

  async function save(rows: Receipt[]) {
    if (savingRef.current || !canSave || (mode === 'file' && reviewInvalidated)) return;
    savingRef.current = true;
    setSaving(true);
    setSaveError('');
    try {
      await onSave(rows);
    } catch (error) {
      setPending(null);
      if (mode === 'file' && error instanceof ReceiptApiError && error.status === 409) {
        setPreview(null);
        setReviewInvalidated(true);
      }
      setSaveError(error instanceof Error ? error.message : 'Не удалось сохранить данные.');
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  function changeField<K extends keyof typeof fields>(field: K, value: (typeof fields)[K]) {
    setFields(values => ({ ...values, [field]: value }));
    setFieldErrors(errors => ({ ...errors, [field]: undefined }));
    setPending(null);
    setSaveError('');
  }

  function submitManual(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (savingRef.current || !canSave) return;
    if (pending) {
      void save([pending]);
      return;
    }
    const { receipt, errors } = validateReceipt(fields, branches, { kind: 'manual' });
    setFieldErrors(errors);
    if (!receipt) return;
    if (recordsByKey.has(recordKey(receipt))) {
      setPending(receipt);
      return;
    }
    void save([receipt]);
  }

  const jsonImport = /\.json$/i.test(fileName);
  const replacements = (preview?.receipts ?? []).flatMap(row => {
    const current = recordsByKey.get(recordKey(row));
    return current ? [current] : [];
  });
  const currentManual = pending ? recordsByKey.get(recordKey(pending)) : undefined;
  const inputDescriptions = (field: keyof typeof fields) => fieldErrors[field] ? 'entry-error-' + field : undefined;
  const fieldHint = (field: keyof typeof fields) => fieldErrors[field]
    ? <small className="field-error" id={'entry-error-' + field}>{fieldErrors[field]}</small> : null;

  return <Dialog title="Добавить данные" onClose={onClose} wide busy={saving}>
    <p className="dialog-intro">Внесите месячный расход по квитанции или загрузите JSON или Excel.</p>
    {!canSave && <div className="message message--info" role="status">
      {workspaceLoading ? 'Загружаем серверные записи…' : 'Для сохранения нужно загрузить серверные записи.'}{' '}
      {!workspaceLoading && <button type="button" className="link-button" onClick={onReload}>Обновить записи</button>}
    </div>}
    <div className="segments" role="group" aria-label="Способ добавления">
      <button type="button" aria-pressed={mode === 'file'} disabled={saving} onClick={() => chooseMode('file')}><UploadCloud size={17} /> Загрузить файл</button>
      <button type="button" aria-pressed={mode === 'manual'} disabled={saving} onClick={() => chooseMode('manual')}><PencilLine size={16} /> Ввести вручную</button>
    </div>
    {mode === 'file' ? <div className="entry-body" key="file">
      <input ref={fileInput} type="file" hidden accept=".json,.xlsx,.xls" onChange={event => {
        void openFile(event.target.files?.[0]);
        event.target.value = '';
      }} />
      <button type="button" className={'dropzone' + (dragging ? ' is-dragging' : '')} disabled={saving} onClick={() => fileInput.current?.click()}
        onDragOver={event => { event.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={event => { event.preventDefault(); setDragging(false); void openFile(event.dataTransfer.files[0]); }}>
        <span className="drop-icon"><FileSpreadsheet size={23} /></span>
        <strong>{loading ? 'Читаем файл…' : fileName || 'Выбрать или перетащить файл'}</strong>
        <span>JSON или Excel (.xlsx, .xls) · до 5 МБ</span>
      </button>
      <button type="button" className="link-button template-link" onClick={() => downloadTemplate(branch.id, period)}><Download size={16} /> Скачать шаблон JSON</button>
      {sheets.length > 1 && <label className="form-field">Лист Excel<select disabled={saving} value={sheetIndex} onChange={event => {
        const next = Number(event.target.value);
        setSheetIndex(next);
        showSheet(sheets[next], fileName);
      }}>{sheets.map((sheet, index) => <option key={sheet.name} value={index}>{sheet.name}</option>)}</select></label>}
      {fileError && <div className="message message--error" role="alert">{fileError}</div>}
      {reviewInvalidated && <button type="button" className="button button--secondary" disabled={!canSave}
        onClick={() => showSheet(sheets[sheetIndex], fileName)}>Проверить файл снова</button>}
      {preview && <section className="import-preview" aria-label="Предпросмотр">
        <div className="preview-heading" role="status">
          <strong>Предпросмотр</strong>
          <span>{preview.receipts.length} из {preview.rowCount} {jsonImport ? 'записей' : 'строк'} готовы</span>
        </div>
        {preview.receipts.length > 0 && <div className="table-scroll"><table className="preview-table">
          <thead><tr><th>{jsonImport ? 'Запись' : 'Строка'}</th><th>ОПС</th><th>Период</th><th>Ресурс</th><th>Объём</th><th>Тариф</th><th>Сумма</th></tr></thead>
          <tbody>{preview.receipts.slice(0, 6).map(row => <tr key={recordKey(row)}>
            <td>{row.source.row}</td><td>{branches.find(branch => branch.id === row.branchId)?.index}</td><td>{monthLabel(row.period)}</td><td>{resources[row.resource].name}</td><td>{number(row.quantity)} {resources[row.resource].unit}</td>
            <td>{row.tariff === undefined ? '—' : rubles(row.tariff)}</td><td>{row.amount === undefined ? '—' : rubles(row.amount)}</td>
          </tr>)}</tbody>
        </table></div>}
        {preview.receipts.length > 6 && <p className="muted more-rows">Показано не более шести записей.</p>}
        {preview.issues.length > 0 && <div className="message message--error" role="alert">
          <strong>Исправьте ошибки в файле перед сохранением.</strong>
          <ul>{preview.issues.slice(0, 25).map(issue => <li key={issue.line}>{jsonImport ? 'Запись' : 'Строка'} {issue.line}. {issue.message}</li>)}</ul>
          {preview.issues.length > 25 && <p>Всего ошибок: {preview.issues.length}. Показаны первые 25.</p>}
        </div>}
        {replacements.length > 0 && <details className="message message--info">
          <summary>Текущие записи на замену ({replacements.length})</summary>
          <ul>{replacements.map(row => <li key={recordKey(row)}>
            {branches.find(branch => branch.id === row.branchId)?.index ?? row.branchId} · {monthLabel(row.period)} · {displayResources[row.resource].name} · {receiptValues(row)}
          </li>)}</ul>
        </details>}
      </section>}
      {saveError && <div className="message message--error" role="alert">{saveError}</div>}
      <div className="dialog-actions">
        <button type="button" className="button button--secondary" disabled={saving} onClick={onClose}>Отмена</button>
        <button type="button" className="button button--primary" disabled={saving || loading || !canSave || !preview?.receipts.length || preview.issues.length > 0}
          onClick={() => { if (preview) void save(preview.receipts); }}><CheckCircle2 size={17} /> {saving ? 'Сохраняем…' : replacements.length ? 'Сохранить с заменой' : 'Сохранить данные'}</button>
      </div>
    </div> : <form className="entry-body" key="manual" onSubmit={submitManual} noValidate>
      {Object.values(fieldErrors).some(Boolean) && <p className="sr-only" role="alert">Проверьте поля формы.</p>}
      <fieldset className="form-grid" disabled={saving} aria-label="Поля квитанции">
        <label className="form-field">Отделение
          <select value={fields.branch} onChange={event => changeField('branch', event.target.value)} aria-describedby={inputDescriptions('branch')}>
            {branches.map(branch => <option key={branch.id} value={branch.id}>{branch.index} · {branch.address}</option>)}
          </select>{fieldHint('branch')}
        </label>
        <label className="form-field">Расчётный месяц
          <input required placeholder="ГГГГ-ММ" value={fields.period} onChange={event => changeField('period', event.target.value)}
            aria-invalid={Boolean(fieldErrors.period)} aria-describedby={inputDescriptions('period')} />
          {fieldHint('period')}
        </label>
        <label className="form-field">Ресурс
          <select value={fields.resource} onChange={event => changeField('resource', event.target.value as Resource)}>
            {(Object.keys(resources) as Resource[]).map(resource => <option key={resource} value={resource}>{resources[resource].name}</option>)}
          </select>
        </label>
        <label className="form-field">Объём, {resources[fields.resource].unit}
          <input required inputMode="decimal" placeholder="Например, 24,5" value={fields.quantity} onChange={event => changeField('quantity', event.target.value)}
            aria-invalid={Boolean(fieldErrors.quantity)} aria-describedby={inputDescriptions('quantity')} />
          {fieldHint('quantity')}
        </label>
        <label className="form-field"><span>Тариф, ₽/{resources[fields.resource].unit} <small>необязательно</small></span>
          <input inputMode="decimal" value={fields.tariff} onChange={event => changeField('tariff', event.target.value)}
            aria-invalid={Boolean(fieldErrors.tariff)} aria-describedby={inputDescriptions('tariff')} />
          {fieldHint('tariff')}
        </label>
        <label className="form-field"><span>Сумма по квитанции, ₽ <small>необязательно</small></span>
          <input inputMode="decimal" value={fields.amount} onChange={event => changeField('amount', event.target.value)}
            aria-invalid={Boolean(fieldErrors.amount)} aria-describedby={inputDescriptions('amount')} />
          {fieldHint('amount')}
        </label>
      </fieldset>
      {pending && <div className="message message--info" role="status">
        {currentManual ? 'Текущая запись — ' + receiptValues(currentManual) + '. ' : ''}Подтвердите замену.
      </div>}
      {saveError && <div className="message message--error" role="alert">{saveError}</div>}
      <div className="dialog-actions">
        <button type="button" className="button button--secondary" disabled={saving} onClick={onClose}>Отмена</button>
        <button type="submit" className="button button--primary" disabled={saving || !canSave}>{saving ? 'Сохраняем…' : pending ? 'Заменить запись' : 'Сохранить квитанцию'} <ArrowRight size={16} /></button>
      </div>
    </form>}
  </Dialog>;
}
