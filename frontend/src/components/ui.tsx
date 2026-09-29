import { AlertCircle, CheckCircle2, Info, Loader2, X } from 'lucide-react';
import {
  useEffect,
  useId,
  useRef,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react';
import { useTranslation } from 'react-i18next';

type Variant = 'primary' | 'brand' | 'secondary' | 'danger' | 'ghost' | 'success' | 'soft';

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-indigo-600 text-white shadow-sm shadow-indigo-600/20 hover:bg-indigo-700',
  brand: 'bg-[var(--color-brand)] text-white shadow-sm hover:brightness-95',
  secondary: 'border border-gray-200 bg-white text-gray-800 hover:bg-gray-50',
  danger: 'bg-red-600 text-white hover:bg-red-700',
  ghost: 'bg-transparent text-gray-600 hover:bg-gray-100',
  success: 'bg-emerald-600 text-white hover:bg-emerald-700',
  soft: 'bg-indigo-50 text-indigo-700 hover:bg-indigo-100',
};

/** Buttons are at least 44px tall on touch screens (WCAG 2.5.5 target size). */
export function Button({
  variant = 'primary',
  busy = false,
  size = 'md',
  className = '',
  children,
  disabled,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; busy?: boolean; size?: 'sm' | 'md' }) {
  const sizes = size === 'sm' ? 'min-h-9 px-3 py-1.5 text-xs' : 'min-h-11 px-4 py-2 text-sm sm:min-h-10';
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || busy}
      className={`inline-flex items-center justify-center gap-2 rounded-xl font-bold transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 ${sizes} ${VARIANTS[variant]} ${className}`}
    >
      {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-gray-200/70 bg-white shadow-[0_1px_2px_rgba(16,24,40,0.04)] sm:rounded-3xl ${className}`}>
      {children}
    </section>
  );
}

export function CardHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-col gap-3 border-b border-gray-100 p-4 sm:p-6 md:flex-row md:items-center md:justify-between">
      <div className="min-w-0">
        <h2 className="text-lg font-black text-gray-900 sm:text-xl">{title}</h2>
        {subtitle && <p className="mt-1 text-sm font-medium text-gray-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  eyebrow,
  actions,
}: {
  title: string;
  subtitle?: string;
  eyebrow?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="mb-5 flex flex-col gap-4 sm:mb-8 md:flex-row md:items-end md:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <p className="mb-1 text-[11px] font-black uppercase tracking-[0.18em] text-[var(--color-brand)]">{eyebrow}</p>
        )}
        <h1 className="text-2xl font-black tracking-tight text-gray-900 sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 text-sm font-medium text-gray-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

const inputClass =
  'w-full min-h-11 rounded-xl border border-gray-200 bg-white px-3 py-2 text-base font-medium text-gray-900 outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100 disabled:bg-gray-50 sm:min-h-10 sm:text-sm';

export function Field({ label, hint, children, id }: { label: string; hint?: string; children: (id: string) => ReactNode; id?: string }) {
  const generated = useId();
  const fieldId = id ?? generated;
  return (
    <div className="space-y-1">
      <label htmlFor={fieldId} className="block text-xs font-bold uppercase tracking-wide text-gray-500">
        {label}
      </label>
      {children(fieldId)}
      {hint && <p className="text-xs text-gray-400">{hint}</p>}
    </div>
  );
}

export function TextInput(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${inputClass} ${props.className ?? ''}`} />;
}

export function Select(props: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={`${inputClass} ${props.className ?? ''}`} />;
}

export function TextArea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`${inputClass} resize-y ${props.className ?? ''}`} />;
}

type Tone = 'gray' | 'amber' | 'blue' | 'green' | 'red' | 'indigo' | 'brand';

export function Badge({ children, tone = 'gray' }: { children: ReactNode; tone?: Tone }) {
  const tones: Record<Tone, string> = {
    gray: 'bg-gray-100 text-gray-700 ring-gray-200',
    amber: 'bg-amber-50 text-amber-800 ring-amber-200',
    blue: 'bg-sky-50 text-sky-800 ring-sky-200',
    green: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
    red: 'bg-red-50 text-red-700 ring-red-200',
    indigo: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
    brand: 'bg-[color-mix(in_srgb,var(--color-brand)_12%,white)] text-[color-mix(in_srgb,var(--color-brand)_75%,black)] ring-[color-mix(in_srgb,var(--color-brand)_30%,white)]',
  };
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-bold ring-1 ring-inset ${tones[tone]}`}>
      {children}
    </span>
  );
}

export function Alert({ kind = 'error', children }: { kind?: 'error' | 'success' | 'info'; children: ReactNode }) {
  const styles = {
    error: 'border-red-200 bg-red-50 text-red-800',
    success: 'border-emerald-200 bg-emerald-50 text-emerald-800',
    info: 'border-indigo-200 bg-indigo-50 text-indigo-900',
  };
  const Icon = kind === 'success' ? CheckCircle2 : kind === 'info' ? Info : AlertCircle;
  return (
    <div role={kind === 'error' ? 'alert' : 'status'} className={`mb-4 flex items-start gap-3 rounded-2xl border p-3 text-sm font-semibold ${styles[kind]}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  const { t } = useTranslation();
  return (
    <div className="flex items-center justify-center p-10" role="status">
      <Loader2 className="h-8 w-8 animate-spin text-[var(--color-brand)]" aria-hidden />
      <span className="sr-only">{label ?? t('common.loading')}</span>
    </div>
  );
}

export function EmptyState({ children, icon }: { children: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-gray-200 bg-gray-50/70 p-8 text-center text-sm font-semibold text-gray-500">
      {icon}
      {children}
    </div>
  );
}

/** Dialog: a bottom sheet on phones, a centred panel from `sm` upwards. */
export function Modal({
  open,
  title,
  subtitle,
  onClose,
  children,
  footer,
  wide = false,
}: {
  open: boolean;
  title: string;
  subtitle?: ReactNode;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  const { t } = useTranslation();
  const dialogRef = useRef<HTMLDivElement>(null);
  const titleId = useId();

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    const { overflow } = document.body.style;
    document.body.style.overflow = 'hidden';
    const first = dialogRef.current?.querySelector<HTMLElement>('input, select, textarea, button:not([data-close])');
    first?.focus({ preventScroll: true });
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = overflow;
      previous?.focus();
    };
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-gray-950/50 backdrop-blur-[2px] sm:items-center sm:p-4" onMouseDown={onClose}>
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={`flex max-h-[92dvh] w-full flex-col overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:max-h-[88vh] sm:rounded-3xl ${wide ? 'sm:max-w-4xl' : 'sm:max-w-lg'}`}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="mx-auto mt-2 h-1.5 w-10 rounded-full bg-gray-200 sm:hidden" aria-hidden />
        <div className="flex items-start justify-between gap-4 border-b border-gray-100 px-5 pb-4 pt-3 sm:p-6">
          <div className="min-w-0">
            <h2 id={titleId} className="text-lg font-black text-gray-900 sm:text-xl">
              {title}
            </h2>
            {subtitle && <div className="mt-1 text-sm font-medium text-gray-500">{subtitle}</div>}
          </div>
          <button
            type="button"
            data-close
            onClick={onClose}
            className="-mr-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-gray-500 hover:bg-gray-100"
            aria-label={t('common.close')}
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>
        <div className="overflow-y-auto overscroll-contain p-5 sm:p-6">{children}</div>
        {footer && (
          <div className="flex flex-col-reverse gap-2 border-t border-gray-100 p-4 pb-[max(1rem,env(safe-area-inset-bottom))] sm:flex-row sm:justify-end">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (id: T) => void }) {
  return (
    <div role="tablist" className="-mx-4 mb-5 flex gap-1 overflow-x-auto border-b border-gray-200 px-4 sm:mx-0 sm:mb-6 sm:px-0">
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          aria-selected={value === tab.id}
          onClick={() => onChange(tab.id)}
          className={`min-h-11 shrink-0 border-b-2 px-4 py-2 text-sm font-bold transition-colors ${
            value === tab.id ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-gray-500 hover:text-gray-900'
          }`}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

/** Pill switch for two or three views (mobile friendly, full width on phones). */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: { id: T; label: string; icon?: ReactNode }[];
  value: T;
  onChange: (id: T) => void;
  label: string;
}) {
  return (
    <div role="tablist" aria-label={label} className="grid auto-cols-fr grid-flow-col gap-1 rounded-2xl border border-gray-200 bg-white p-1 shadow-sm">
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          role="tab"
          aria-selected={value === option.id}
          onClick={() => onChange(option.id)}
          className={`flex min-h-11 items-center justify-center gap-2 rounded-xl px-3 text-sm font-black transition ${
            value === option.id ? 'bg-indigo-600 text-white shadow-sm' : 'text-gray-500 hover:bg-gray-50'
          }`}
        >
          {option.icon}
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function Initials({ name, tone = 'indigo' }: { name: string; tone?: 'indigo' | 'gray' | 'brand' }) {
  const initials = name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase();
  const tones = {
    indigo: 'bg-indigo-100 text-indigo-700',
    gray: 'bg-gray-100 text-gray-500',
    brand: 'bg-[color-mix(in_srgb,var(--color-brand)_15%,white)] text-[color-mix(in_srgb,var(--color-brand)_75%,black)]',
  };
  return (
    <span aria-hidden className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-xs font-black ${tones[tone]}`}>
      {initials}
    </span>
  );
}

export function StatCard({ label, value, hint, dark = false }: { label: string; value: ReactNode; hint?: string; dark?: boolean }) {
  return (
    <div className={`rounded-2xl p-4 sm:rounded-3xl sm:p-5 ${dark ? 'bg-[var(--color-sidebar)] text-white' : 'border border-gray-200/70 bg-white'}`}>
      <p className={`text-[11px] font-black uppercase tracking-wide ${dark ? 'text-[var(--color-brand)]' : 'text-gray-400'}`}>{label}</p>
      <p className={`mt-1 text-2xl font-black sm:text-3xl ${dark ? 'text-white' : 'text-gray-900'}`}>{value}</p>
      {hint && <p className={`mt-1 text-xs font-semibold ${dark ? 'text-gray-300' : 'text-gray-500'}`}>{hint}</p>}
    </div>
  );
}

/** Occupancy of a room slot: green, indigo from 75 %, red when full. */
export function OccupancyBar({ occupancy, capacity, label }: { occupancy: number; capacity: number; label?: string }) {
  const percent = capacity > 0 ? Math.min(100, Math.round((occupancy / capacity) * 100)) : 0;
  const full = capacity > 0 && occupancy >= capacity;
  const color = full ? 'bg-red-500' : percent >= 75 ? 'bg-indigo-500' : 'bg-[var(--color-brand)]';
  return (
    <div>
      <div className="mb-1 flex justify-between text-[11px] font-bold text-gray-500">
        <span>{label ?? `${occupancy}/${capacity}`}</span>
        <span>{percent}%</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-gray-100" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
        <div className={`h-full rounded-full transition-all ${color}`} style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}
