import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, unwrap, type Schemas } from '../api/client';
import { addDays, parseIsoDate, toIsoDate } from './dates';

export type Calendar = Schemas['CalendarOut'];
export type Occurrence = Schemas['OccurrenceOut'];
export type Roster = Schemas['RosterOut'];
export type RosterEntry = Schemas['RosterEntryOut'];
export type StudentRecord = Schemas['StudentRecordOut'];

/** Calendar of one week (the API keeps only the school's teaching days).
 * `mine`: only the caller's own slots as teacher or substitute (teaching screen). */
export function useWeekCalendar(monday: string, { mine = false }: { mine?: boolean } = {}) {
  const end = toIsoDate(addDays(parseIsoDate(monday), 6));
  return useQuery({
    queryKey: ['calendar', monday, mine],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/timetable/calendar', { params: { query: { start: monday, end, mine } } })),
  });
}

export function useRoster(slotId: string | null, date: string | null) {
  return useQuery({
    queryKey: ['roster', slotId, date],
    enabled: Boolean(slotId && date),
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/timetable/occurrences/{slot_id}/{date}', {
          params: { path: { slot_id: slotId ?? '', date: date ?? '' } },
        }),
      ),
  });
}

export function useStudentRecord(studentId: string | null) {
  return useQuery({
    queryKey: ['record', studentId],
    enabled: Boolean(studentId),
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/records/students/{student_id}', { params: { path: { student_id: studentId ?? '' } } }),
      ),
  });
}

/** Refetch everything that shows bookings, rosters, proposals or hours. */
export function useRefreshTimetable() {
  const queryClient = useQueryClient();
  return () => {
    for (const key of ['calendar', 'roster', 'assignments', 'record', 'notifications']) {
      void queryClient.invalidateQueries({ queryKey: [key] });
    }
  };
}

export function exportUrl(studentId: string, format: 'pdf' | 'xlsx' | 'csv'): string {
  return `/api/v1/records/students/${encodeURIComponent(studentId)}/export?format=${format}`;
}

/** Occurrences grouped by date, in calendar order. */
export function byDate(calendar: Calendar | undefined): Map<string, Occurrence[]> {
  const map = new Map<string, Occurrence[]>();
  for (const day of calendar?.days ?? []) map.set(day.date, []);
  for (const occurrence of calendar?.occurrences ?? []) map.get(occurrence.date)?.push(occurrence);
  return map;
}
