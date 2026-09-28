/** Date helpers. Weekday indexes follow the API: 0 = Monday … 6 = Sunday. */

const MONDAY = new Date(Date.UTC(2024, 0, 1)); // 2024-01-01 was a Monday

export function weekdayName(index: number, locale: string, style: 'long' | 'short' = 'long'): string {
  const date = new Date(MONDAY.getTime() + index * 86_400_000);
  const name = new Intl.DateTimeFormat(locale, { weekday: style, timeZone: 'UTC' }).format(date);
  return name.charAt(0).toUpperCase() + name.slice(1);
}

export function toIsoDate(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function mondayOf(date: Date): Date {
  const copy = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const shift = (copy.getDay() + 6) % 7;
  copy.setDate(copy.getDate() - shift);
  return copy;
}

export function addDays(date: Date, days: number): Date {
  const copy = new Date(date);
  copy.setDate(copy.getDate() + days);
  return copy;
}

export function parseIsoDate(value: string): Date {
  const [y, m, d] = value.split('-').map(Number);
  return new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1);
}

export function formatDate(value: string | null | undefined, locale: string): string {
  if (!value) return '—';
  const date = value.length === 10 ? parseIsoDate(value) : new Date(value);
  return new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'short', year: 'numeric' }).format(date);
}

export function formatDateTime(value: string | null | undefined, locale: string): string {
  if (!value) return '—';
  return new Intl.DateTimeFormat(locale, { dateStyle: 'short', timeStyle: 'short' }).format(new Date(value));
}

export function formatTime(value: string): string {
  return value.slice(0, 5);
}

export function isFuture(isoDate: string): boolean {
  return parseIsoDate(isoDate) > new Date();
}
