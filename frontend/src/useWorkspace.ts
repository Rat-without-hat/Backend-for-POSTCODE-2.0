import { useEffect, useState } from 'react';
import { fetchBranches, fetchHistory, fetchReceipts, ReceiptApiError, saveReceipts } from './api';
import { branches as demoBranches } from './demo';
import { overlayReceipts, type Branch, type Receipt, type WorkspaceHistory } from './domain';
import { loadSavedReceipts, persistReceipts, receiptStorageKey } from './storage';

export const apiMode = import.meta.env.VITE_POSTCODE_MODE === 'api';

type WorkspaceState = {
  branches: Branch[];
  receipts: Receipt[];
  history: WorkspaceHistory;
  revision: string | null;
  loading: boolean;
  error: string | null;
};

const storageError = 'Локальное хранилище недоступно или содержит повреждённые данные. Учебный обзор доступен.';
const apiError = 'Не удалось загрузить рабочее пространство. Проверьте подключение к FastAPI и повторите попытку.';
const emptyHistory: WorkspaceHistory = { receipts: [], recommendations: [] };

function readBrowserState(): WorkspaceState {
  const state = { branches: demoBranches, receipts: [], history: emptyHistory, revision: null, loading: false, error: null };
  try { return { ...state, receipts: loadSavedReceipts() }; }
  catch { return { ...state, error: storageError }; }
}

export function useWorkspace() {
  const [state, setState] = useState<WorkspaceState>(() => apiMode
    ? { branches: demoBranches, receipts: [], history: emptyHistory, revision: null, loading: true, error: null }
    : readBrowserState());
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!apiMode) {
      function sync(event: StorageEvent) {
        if (event.key === receiptStorageKey || event.key === null) setState(readBrowserState());
      }
      window.addEventListener('storage', sync);
      return () => window.removeEventListener('storage', sync);
    }

    const controller = new AbortController();
    const { signal } = controller;
    void Promise.all([fetchBranches(signal), fetchReceipts(signal), fetchHistory(signal)]).then(([branches, snapshot, history]) => {
      if (!signal.aborted) setState({ ...snapshot, branches, history, loading: false, error: null });
    }, () => {
      if (!signal.aborted) setState(current => ({
        ...current, revision: null, loading: false, error: apiError,
      }));
    });
    return () => controller.abort();
  }, [attempt]);

  function reload() {
    if (!apiMode) {
      setState(readBrowserState());
      return;
    }
    setState(current => ({ ...current, revision: null, loading: true, error: null }));
    setAttempt(value => value + 1);
  }

  async function save(rows: Receipt[]) {
    if (!apiMode) {
      try {
        const receipts = overlayReceipts(loadSavedReceipts(), rows);
        persistReceipts(receipts);
        setState(current => ({ ...current, receipts, error: null }));
      } catch {
        setState(current => ({ ...current, error: storageError }));
        throw new Error('Не удалось сохранить записи в этом браузере.');
      }
      return;
    }

    if (!state.revision) throw new Error('Серверные данные ещё не загружены.');
    try {
      const snapshot = await saveReceipts(rows, state.revision);
      setState(current => ({ ...current, ...snapshot, error: null }));
    } catch (error) {
      if (!(error instanceof ReceiptApiError) || error.status !== 409) throw error;
      try {
        const snapshot = await fetchReceipts();
        setState(current => ({ ...current, ...snapshot }));
      } catch {
        setState(current => ({ ...current, revision: null, error: apiError }));
        throw new ReceiptApiError('Данные изменились. Обновите серверные записи перед повторным сохранением.', 409);
      }
      throw new ReceiptApiError('Данные обновились. Сверьте текущие записи перед повторным сохранением.', 409);
    }
  }

  return { ...state, reload, save };
}
