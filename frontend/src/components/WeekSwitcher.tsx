import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { addDays, formatDate, mondayOf, toIsoDate } from '../lib/dates';

/** Week navigation (previous · current · next); the value is the ISO date of the week's Monday. */
export function WeekSwitcher({ value, onChange }: { value: string; onChange: (monday: string) => void }) {
  const { t, i18n } = useTranslation();
  const monday = new Date(`${value}T00:00:00`);
  const current = toIsoDate(mondayOf(new Date()));
  const button = 'flex h-11 w-11 items-center justify-center rounded-xl border border-gray-200 bg-white text-gray-700 hover:bg-gray-50 sm:h-10 sm:w-10';
  return (
    <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
      <button type="button" onClick={() => onChange(toIsoDate(addDays(monday, -7)))} className={button} aria-label={t('schedule.previousWeek')}>
        <ChevronLeft className="h-4 w-4" aria-hidden />
      </button>
      <button
        type="button"
        onClick={() => onChange(current)}
        className={`min-h-11 flex-1 rounded-xl px-3 text-xs font-black uppercase tracking-wide sm:min-h-10 sm:flex-none ${
          value === current ? 'bg-indigo-600 text-white' : 'border border-gray-200 bg-white text-gray-600'
        }`}
      >
        {t('schedule.currentWeek')}
      </button>
      <button type="button" onClick={() => onChange(toIsoDate(addDays(monday, 7)))} className={button} aria-label={t('schedule.nextWeek')}>
        <ChevronRight className="h-4 w-4" aria-hidden />
      </button>
      <span className="w-full text-center text-xs font-semibold text-gray-500 sm:ml-1 sm:w-auto sm:text-sm">
        {t('schedule.weekOf', { date: formatDate(value, i18n.language) })}
      </span>
    </div>
  );
}

export function currentMonday(): string {
  return toIsoDate(mondayOf(new Date()));
}
