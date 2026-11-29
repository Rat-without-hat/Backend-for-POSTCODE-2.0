import { useEffect, useId, useRef, type ReactNode } from 'react';
import { AlertCircle, Check, Clock3, Droplet, Flame, Minus, Mountain, Thermometer, X, Zap } from 'lucide-react';
import { statusLabels, type Status } from './domain';

export const resourceIcons = { electricity: Zap, water: Droplet, heat: Thermometer, gas: Flame, coal: Mountain };

export function StatusPill({ status }: { status: Status }) {
  const Icon = status === 'normal' ? Check : status === 'missing' || status === 'unflagged' ? Minus : status === 'unassessed' ? Clock3 : AlertCircle;
  return <span className={'status status--' + status}><Icon size={13} aria-hidden="true" />{statusLabels[status]}</span>;
}

export function Dialog({ title, children, onClose, wide = false, busy = false }: { title: string; children: ReactNode; onClose: () => void; wide?: boolean; busy?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    const trigger = document.activeElement;
    dialog?.showModal();
    return () => {
      dialog?.close();
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
    };
  }, []);

  return <dialog ref={ref} aria-labelledby={id} className={wide ? 'dialog dialog--wide' : 'dialog'}
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    <div className="dialog-heading">
      <h2 id={id}>{title}</h2>
      <button type="button" className="icon-button" disabled={busy} onClick={onClose} aria-label="Закрыть"><X size={21} /></button>
    </div>
    {children}
  </dialog>;
}
