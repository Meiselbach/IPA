import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { addDays, formatDate, mondayOf, toIsoDate } from '../lib/dates';

/** Week navigation; the value is the ISO date of the week's Monday. */
export function WeekSwitcher({ value, onChange }: { value: string; onChange: (monday: string) => void }) {
  const { t, i18n } = useTranslation();
  const monday = new Date(`${value}T00:00:00`);
  const current = toIsoDate(mondayOf(new Date()));
  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        onClick={() => onChange(toIsoDate(addDays(monday, -7)))}
        className="rounded-xl border border-gray-200 bg-white p-2 hover:bg-gray-50"
        aria-label={t('schedule.previousWeek')}
      >
        <ChevronLeft className="h-4 w-4" aria-hidden />
      </button>
      <button
        type="button"
        onClick={() => onChange(current)}
        className={`rounded-xl px-3 py-2 text-xs font-black uppercase tracking-wide ${value === current ? 'bg-indigo-600 text-white' : 'bg-white text-gray-600'}`}
      >
        {t('schedule.currentWeek')}
      </button>
      <button
        type="button"
        onClick={() => onChange(toIsoDate(addDays(monday, 7)))}
        className="rounded-xl border border-gray-200 bg-white p-2 hover:bg-gray-50"
        aria-label={t('schedule.nextWeek')}
      >
        <ChevronRight className="h-4 w-4" aria-hidden />
      </button>
      <span className="ml-2 text-sm font-semibold text-gray-500">
        {t('schedule.weekOf', { date: formatDate(value, i18n.language) })}
      </span>
    </div>
  );
}

export function currentMonday(): string {
  return toIsoDate(mondayOf(new Date()));
}
