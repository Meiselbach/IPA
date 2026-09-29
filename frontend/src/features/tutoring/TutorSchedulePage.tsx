import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Alert, PageHeader, Spinner } from '../../components/ui';
import { currentMonday, WeekSwitcher } from '../../components/WeekSwitcher';
import { errorMessage } from '../../lib/errors';
import { byDate, useWeekCalendar, type Occurrence } from '../../lib/timetable';
import { RosterDialog, WeekBoard } from '../teaching/TeacherSchedulePage';

/** Tutors see every room slot of the school and who booked it (read-only rosters). */
export function TutorSchedulePage() {
  const { t } = useTranslation();
  const [week, setWeek] = useState(currentMonday);
  const [open, setOpen] = useState<Occurrence | null>(null);
  const calendar = useWeekCalendar(week);
  const days = byDate(calendar.data);
  return (
    <div>
      <PageHeader
        eyebrow={t('tutor.portal')}
        title={t('tutor.scheduleTitle')}
        subtitle={t('tutor.scheduleSubtitle')}
        actions={<WeekSwitcher value={week} onChange={setWeek} />}
      />
      {calendar.isPending ? (
        <Spinner />
      ) : calendar.isError ? (
        <Alert>{errorMessage(t, calendar.error)}</Alert>
      ) : (
        <WeekBoard
          occurrences={days}
          days={[...days.keys()]}
          onOpen={setOpen}
          extra={(o) =>
            o.own_group_count > 0 ? (
              <p className="mt-2 text-xs font-black text-indigo-700">{t('tutor.fromMyGroup', { count: o.own_group_count })}</p>
            ) : null
          }
        />
      )}
      <RosterDialog occurrence={open} onClose={() => setOpen(null)} />
    </div>
  );
}
