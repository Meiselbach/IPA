import { useTranslation } from 'react-i18next';
import { ScheduleBoard } from '../../components/ScheduleBoard';
import { PageHeader } from '../../components/ui';

export function TeacherSchedulePage() {
  const { t } = useTranslation();
  return (
    <div>
      <PageHeader title={t('teaching.scheduleTitle')} subtitle={t('teaching.scheduleSubtitle')} />
      <ScheduleBoard mode="teaching" />
    </div>
  );
}

export function SchoolSchedulePage() {
  const { t } = useTranslation();
  return (
    <div>
      <PageHeader title={t('schedule.title.school')} subtitle={t('schedule.subtitle.school')} />
      <ScheduleBoard mode="school" />
    </div>
  );
}
