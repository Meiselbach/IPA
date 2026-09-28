import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, MapPin, Plus, X } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { StatusBadge } from '../../components/StatusBadge';
import { Alert, Button, Card, CardHeader, EmptyState, Modal, PageHeader, Spinner } from '../../components/ui';
import { currentMonday, WeekSwitcher } from '../../components/WeekSwitcher';
import { formatDate, formatTime, weekdayName } from '../../lib/dates';
import { errorMessage } from '../../lib/errors';

type Schedule = Schemas['StudentScheduleOut'];

interface Target {
  weekday: number;
  date: string;
  slotId: string;
}

export function StudentSchedulePage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [week, setWeek] = useState(currentMonday);
  const [target, setTarget] = useState<Target | null>(null);
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);

  const schedule = useQuery({
    queryKey: ['schedule', 'me', week],
    queryFn: async () => unwrap(await api.GET('/api/v1/schedule/me', { params: { query: { week } } })),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['schedule'] });
    void queryClient.invalidateQueries({ queryKey: ['assignments'] });
  };

  const place = useMutation({
    mutationFn: async ({ assignmentId, weekday, slotId }: { assignmentId: string; weekday: number; slotId: string }) =>
      unwrap(await api.POST('/api/v1/enrollments', { body: { assignment_id: assignmentId, weekday, time_slot_id: slotId } })),
    onSuccess: () => {
      setTarget(null);
      setMessage({ kind: 'success', text: t('student.placed') });
      refresh();
    },
    onError: (error) => setMessage({ kind: 'error', text: errorMessage(t, error) }),
  });

  const remove = useMutation({
    mutationFn: async (enrollmentId: string) =>
      unwrap(await api.DELETE('/api/v1/enrollments/{enrollment_id}', { params: { path: { enrollment_id: enrollmentId } } })),
    onSuccess: () => {
      setMessage({ kind: 'success', text: t('student.removed') });
      refresh();
    },
    onError: (error) => setMessage({ kind: 'error', text: errorMessage(t, error) }),
  });

  const data = schedule.data;
  const inProgress = (data?.assignments ?? []).filter((a) => a.status === 'IN_PROGRESS');

  return (
    <div>
      <PageHeader title={t('student.scheduleTitle')} subtitle={t('student.scheduleSubtitle')} />
      {message && <Alert kind={message.kind}>{message.text}</Alert>}
      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Card>
          <CardHeader title={t('student.weekTitle')} actions={<WeekSwitcher value={week} onChange={setWeek} />} />
          <div className="p-6">
            {schedule.isPending && <Spinner />}
            {schedule.isError && <Alert>{errorMessage(t, schedule.error)}</Alert>}
            {data && data.time_slots.length === 0 && <EmptyState>{t('student.noTimeSlots')}</EmptyState>}
            {data && data.time_slots.length > 0 && (
              <div className="overflow-x-auto">
                <div className="grid min-w-[860px] gap-4" style={{ gridTemplateColumns: `repeat(${data.days.length}, minmax(0, 1fr))` }}>
                  {data.days.map((day) => (
                    <section key={day.weekday} className="overflow-hidden rounded-2xl border border-gray-100 bg-gray-50">
                      <div className="p-3 text-white" style={{ background: 'var(--color-brand)' }}>
                        <p className="font-black">{weekdayName(day.weekday, i18n.language)}</p>
                        <p className="text-xs font-bold">{formatDate(day.date, i18n.language)}</p>
                      </div>
                      <div className="space-y-3 p-3">
                        {data.time_slots.map((slot) => (
                          <DaySlot
                            key={slot.id}
                            data={data}
                            weekday={day.weekday}
                            slotId={slot.id}
                            slotLabel={`${formatTime(slot.start_time)}–${formatTime(slot.end_time)}`}
                            busy={remove.isPending}
                            onChoose={() => {
                              setMessage(null);
                              setTarget({ weekday: day.weekday, date: day.date, slotId: slot.id });
                            }}
                            onRemove={(id) => remove.mutate(id)}
                          />
                        ))}
                      </div>
                    </section>
                  ))}
                </div>
              </div>
            )}
          </div>
        </Card>
        <Card className="self-start">
          <CardHeader title={t('student.inProgressTitle')} subtitle={t('student.inProgressSubtitle')} />
          <ul className="space-y-3 p-6">
            {inProgress.length === 0 && <EmptyState>{t('student.noInProgress')}</EmptyState>}
            {inProgress.map((a) => (
              <li key={a.id} className="rounded-2xl bg-gray-50 p-4">
                <p className="text-[10px] font-black uppercase tracking-widest" style={{ color: a.activity.ambit.color }}>
                  {a.activity.ambit.name}
                </p>
                <p className="font-black">{a.activity.title}</p>
                <p className="mt-2 text-xs font-bold text-gray-500">
                  {t('student.classesSummary', { done: a.class_count, planned: a.planned_count })}
                </p>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      {target && data && (
        <Modal
          open
          wide
          title={`${weekdayName(target.weekday, i18n.language)} ${formatDate(target.date, i18n.language)}`}
          onClose={() => setTarget(null)}
        >
          <ChooseProposal data={data} target={target} busy={place.isPending} onChoose={(id) => place.mutate({ assignmentId: id, weekday: target.weekday, slotId: target.slotId })} />
        </Modal>
      )}
    </div>
  );
}

function DaySlot({
  data,
  weekday,
  slotId,
  slotLabel,
  busy,
  onChoose,
  onRemove,
}: {
  data: Schedule;
  weekday: number;
  slotId: string;
  slotLabel: string;
  busy: boolean;
  onChoose: () => void;
  onRemove: (enrollmentId: string) => void;
}) {
  const { t } = useTranslation();
  const placement = data.placements.find((p) => p.weekday === weekday && p.time_slot_id === slotId);
  if (placement) {
    return (
      <div className="min-h-40 rounded-2xl border border-indigo-100 bg-white p-4">
        <p className="text-[10px] font-black text-gray-400">{slotLabel}</p>
        <p className="text-[10px] font-black uppercase tracking-widest" style={{ color: placement.activity.ambit.color }}>
          {placement.activity.ambit.name}
        </p>
        <p className="mt-1 font-black leading-tight">{placement.activity.title}</p>
        <p className="mt-3 flex items-center gap-1 text-xs font-bold text-gray-500">
          <MapPin className="h-3.5 w-3.5" aria-hidden />
          {placement.space?.name ?? placement.activity.space?.name ?? t('common.pendingSpace')}
        </p>
        {placement.attended && (
          <p className="mt-2 flex items-center gap-1 text-xs font-bold text-green-700">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
            {t('student.attendedThisWeek')}
          </p>
        )}
        <Button variant="ghost" className="mt-3 px-2 py-1 text-xs" busy={busy} onClick={() => onRemove(placement.enrollment_id)}>
          <X className="h-3.5 w-3.5" aria-hidden />
          {t('student.removeFromDay')}
        </Button>
      </div>
    );
  }
  const available = data.assignments.length > 0;
  return (
    <button
      type="button"
      onClick={onChoose}
      disabled={!available}
      className="flex min-h-40 w-full flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[var(--color-brand)] bg-white p-4 text-center disabled:border-gray-200 disabled:opacity-60"
    >
      <p className="text-[10px] font-black text-gray-400">{slotLabel}</p>
      <Plus className="h-7 w-7 text-[var(--color-brand)]" aria-hidden />
      <span className="mt-2 text-sm font-black">{available ? t('student.chooseProposal') : t('student.emptyDay')}</span>
    </button>
  );
}

function ChooseProposal({ data, target, busy, onChoose }: { data: Schedule; target: Target; busy: boolean; onChoose: (assignmentId: string) => void }) {
  const { t } = useTranslation();
  if (data.assignments.length === 0) return <EmptyState>{t('student.noProposals')}</EmptyState>;
  return (
    <ul className="grid gap-3 md:grid-cols-2">
      {data.assignments.map((a) => {
        const occupancy = data.occupancy.find(
          (o) => o.activity_id === a.activity.id && o.weekday === target.weekday && o.time_slot_id === target.slotId,
        );
        const already = data.placements.some((p) => p.assignment_id === a.id && p.weekday === target.weekday && p.time_slot_id === target.slotId);
        return (
          <li key={a.id}>
            <button
              type="button"
              disabled={busy || already}
              onClick={() => onChoose(a.id)}
              className="w-full rounded-2xl border border-gray-100 p-4 text-left hover:border-indigo-300 disabled:opacity-50"
            >
              <div className="flex items-center justify-between gap-2">
                <StatusBadge status={a.status} />
                <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-black text-emerald-700">
                  {occupancy?.capacity ? t('student.places', { enrolled: occupancy.enrolled, capacity: occupancy.capacity }) : t('student.enrolled', { count: occupancy?.enrolled ?? 0 })}
                </span>
              </div>
              <p className="mt-2 font-black">{a.activity.title}</p>
              <p className="text-xs font-semibold text-gray-500">{a.activity.space?.name ?? t('common.pendingSpace')}</p>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
