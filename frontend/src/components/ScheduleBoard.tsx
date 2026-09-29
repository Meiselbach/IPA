import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { DoorOpen, Users } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../api/client';
import { formatDate, formatTime, isFuture, weekdayName } from '../lib/dates';
import { errorMessage } from '../lib/errors';
import { StatusBadge } from './StatusBadge';
import { Alert, Card, CardHeader, EmptyState, Initials, Modal, Spinner } from './ui';
import { currentMonday, WeekSwitcher } from './WeekSwitcher';

type Board = Schemas['BoardOut'];
type BoardSession = Schemas['BoardSessionOut'];

export type BoardMode = 'teaching' | 'tutoring' | 'school';

interface Cell {
  weekday: number;
  date: string;
  spaceId: string;
  spaceName: string;
}

/** Weekly timetable by day and space; opens rosters to mark attendance or presence. */
export function ScheduleBoard({ mode }: { mode: BoardMode }) {
  const { t, i18n } = useTranslation();
  const [week, setWeek] = useState(currentMonday);
  const [cell, setCell] = useState<Cell | null>(null);
  const board = useQuery({
    queryKey: ['schedule', 'board', week],
    queryFn: async () => unwrap(await api.GET('/api/v1/schedule/board', { params: { query: { week } } })),
  });

  const spaces = useMemo(() => visibleSpaces(board.data, mode), [board.data, mode]);

  return (
    <Card>
      <CardHeader title={t(`schedule.title.${mode}`)} subtitle={t(`schedule.subtitle.${mode}`)} actions={<WeekSwitcher value={week} onChange={setWeek} />} />
      <div className="p-6">
        {board.isPending && <Spinner />}
        {board.isError && <Alert>{errorMessage(t, board.error)}</Alert>}
        {board.data && spaces.length === 0 && <EmptyState>{t('schedule.noSpaces')}</EmptyState>}
        {board.data && spaces.length > 0 && (
          <div className="overflow-x-auto">
            <div className="grid min-w-[900px] gap-4" style={{ gridTemplateColumns: `repeat(${board.data.days.length}, minmax(0, 1fr))` }}>
              {board.data.days.map((day) => (
                <section key={day.weekday} className="overflow-hidden rounded-2xl border border-gray-100 bg-gray-50">
                  <div className="p-3 text-white" style={{ background: 'var(--color-brand)' }}>
                    <p className="font-black">{weekdayName(day.weekday, i18n.language)}</p>
                    <p className="text-xs font-bold">{formatDate(day.date, i18n.language)}</p>
                  </div>
                  <ul className="max-h-[60vh] space-y-2 overflow-y-auto p-2">
                    {spaces.map((space) => {
                      const sessions = board.data.sessions.filter((s) => s.weekday === day.weekday && s.space?.id === space.id);
                      const students = sessions.reduce((sum, s) => sum + (mode === 'tutoring' ? s.visible_count : s.enrolled_count), 0);
                      return (
                        <li key={space.id}>
                          <button
                            type="button"
                            onClick={() => setCell({ weekday: day.weekday, date: day.date, spaceId: space.id, spaceName: space.name })}
                            className="flex w-full items-center gap-2 rounded-xl border border-white bg-white p-2 text-left text-sm font-bold hover:border-[var(--color-brand)]"
                          >
                            <DoorOpen className="h-4 w-4 shrink-0 text-[var(--color-brand)]" aria-hidden />
                            <span className="flex-1 leading-tight">{space.name}</span>
                            <span className="inline-flex items-center gap-1 rounded-full bg-gray-100 px-2 text-xs" aria-label={t('schedule.studentCount', { count: students })}>
                              <Users className="h-3 w-3" aria-hidden />
                              {students}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              ))}
            </div>
          </div>
        )}
      </div>
      {cell && board.data && (
        <Modal
          open
          wide
          title={`${weekdayName(cell.weekday, i18n.language)} ${formatDate(cell.date, i18n.language)} · ${cell.spaceName}`}
          onClose={() => setCell(null)}
        >
          <CellSessions
            sessions={board.data.sessions.filter((s) => s.weekday === cell.weekday && s.space?.id === cell.spaceId)}
            date={cell.date}
            board={board.data}
            mode={mode}
          />
        </Modal>
      )}
    </Card>
  );
}

function visibleSpaces(board: Board | undefined, mode: BoardMode) {
  if (!board) return [];
  const withSessions = new Set(board.sessions.filter((s) => (mode === 'tutoring' ? s.visible_count > 0 : true)).map((s) => s.space?.id));
  return board.spaces
    .filter((space) => {
      if (mode === 'school') return space.is_available || withSessions.has(space.id);
      if (mode === 'teaching') return space.assigned_to_me || withSessions.has(space.id);
      return withSessions.has(space.id);
    })
    .sort((a, b) => a.position - b.position || a.name.localeCompare(b.name));
}

function CellSessions({ sessions, date, board, mode }: { sessions: BoardSession[]; date: string; board: Board; mode: BoardMode }) {
  const { t } = useTranslation();
  const [selected, setSelected] = useState<string | null>(sessions.length === 1 ? (sessions[0]?.id ?? null) : null);
  if (sessions.length === 0) return <EmptyState>{t('schedule.noSessions')}</EmptyState>;
  if (mode === 'tutoring') {
    // Tutors see every proposal in this room at once, filtered to their own students.
    return (
      <div className="space-y-6">
        {sessions
          .filter((s) => s.visible_count > 0)
          .map((s) => (
            <Roster key={s.id} sessionId={s.id} date={date} title={s.activity.title} />
          ))}
      </div>
    );
  }
  if (selected) {
    const session = sessions.find((s) => s.id === selected);
    return (
      <div className="space-y-4">
        {sessions.length > 1 && (
          <button type="button" className="text-sm font-bold text-indigo-600" onClick={() => setSelected(null)}>
            ← {t('schedule.backToProposals')}
          </button>
        )}
        <Roster sessionId={selected} date={date} title={session?.activity.title ?? ''} />
      </div>
    );
  }
  const slotName = (id: string) => board.time_slots.find((slot) => slot.id === id);
  return (
    <ul className="grid gap-3 md:grid-cols-2">
      {sessions.map((s) => {
        const slot = slotName(s.time_slot_id);
        return (
          <li key={s.id}>
            <button type="button" onClick={() => setSelected(s.id)} className="w-full rounded-2xl border border-gray-100 p-4 text-left hover:border-indigo-300">
              <p className="font-black">{s.activity.title}</p>
              <p className="text-[10px] font-black uppercase tracking-widest" style={{ color: s.activity.ambit.color }}>
                {s.activity.ambit.name}
              </p>
              <p className="mt-2 text-xs font-semibold text-gray-500">
                {slot ? `${formatTime(slot.start_time)}–${formatTime(slot.end_time)}` : ''} · {t('schedule.studentCount', { count: s.enrolled_count })}
              </p>
              {s.status === 'CANCELLED' && <StatusBadge status="CANCELLED" />}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function Roster({ sessionId, date, title }: { sessionId: string; date: string; title: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [error, setError] = useState('');
  const roster = useQuery({
    queryKey: ['schedule', 'roster', sessionId, date],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/schedule/sessions/{session_id}/roster', {
          params: { path: { session_id: sessionId }, query: { date } },
        }),
      ),
  });
  const mark = useMutation({
    mutationFn: async ({ enrollmentId, kind, present }: { enrollmentId: string; kind: 'attendance' | 'presence'; present: boolean }) => {
      const path = kind === 'attendance' ? '/api/v1/enrollments/{enrollment_id}/attendance/{date}' : '/api/v1/enrollments/{enrollment_id}/presence/{date}';
      return unwrap(await api.PUT(path, { params: { path: { enrollment_id: enrollmentId, date } }, body: { present } }));
    },
    onSuccess: () => {
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['schedule'] });
      void queryClient.invalidateQueries({ queryKey: ['assignments'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });

  const future = isFuture(date);
  if (roster.isPending) return <Spinner />;
  if (roster.isError) return <Alert>{errorMessage(t, roster.error)}</Alert>;
  return (
    <section className="overflow-hidden rounded-2xl border border-gray-100">
      <div className="flex items-center justify-between border-b border-gray-100 bg-gray-50 p-4">
        <p className="font-black">{title}</p>
        <span className="text-xs font-bold text-gray-500">{t('schedule.studentCount', { count: roster.data.entries.length })}</span>
      </div>
      {error && <div className="p-3"><Alert>{error}</Alert></div>}
      {future && <p className="p-3 text-xs font-semibold text-amber-700">{t('schedule.futureDate')}</p>}
      {roster.data.entries.length === 0 ? (
        <div className="p-4"><EmptyState>{t('schedule.noStudents')}</EmptyState></div>
      ) : (
        <ul className="divide-y divide-gray-100">
          {roster.data.entries.map((entry) => (
            <li key={entry.enrollment_id} className="flex flex-col gap-3 p-4 md:flex-row md:items-center md:justify-between">
              <div className="flex items-center gap-3">
                <Initials name={entry.student.full_name} />
                <div>
                  <p className="text-sm font-black">{entry.student.full_name}</p>
                  <p className="text-xs text-gray-500">{entry.student.groups.join(', ')}</p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <StatusBadge status={entry.assignment_status} />
                {entry.can_mark_attendance && (
                  <label className="inline-flex items-center gap-2 rounded-xl bg-gray-50 px-3 py-2 text-sm font-bold">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-indigo-600"
                      checked={entry.class_attended}
                      disabled={future || mark.isPending}
                      aria-label={`${t('schedule.attended')}: ${entry.student.full_name}`}
                      onChange={(e) => mark.mutate({ enrollmentId: entry.enrollment_id, kind: 'attendance', present: e.target.checked })}
                    />
                    {t('schedule.attended')}
                  </label>
                )}
                {entry.can_check_presence && (
                  <label className="inline-flex items-center gap-2 rounded-xl bg-gray-50 px-3 py-2 text-sm font-bold">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-indigo-600"
                      checked={entry.presence_checked}
                      disabled={future || mark.isPending}
                      aria-label={`${t('schedule.present')}: ${entry.student.full_name}`}
                      onChange={(e) => mark.mutate({ enrollmentId: entry.enrollment_id, kind: 'presence', present: e.target.checked })}
                    />
                    {t('schedule.present')}
                  </label>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
