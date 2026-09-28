import { useTranslation } from 'react-i18next';
import { ScheduleBoard } from '../../components/ScheduleBoard';
import { PageHeader } from '../../components/ui';

export function TutorSchedulePage() {
  const { t } = useTranslation();
  return (
    <div>
      <PageHeader title={t('tutoring.scheduleTitle')} subtitle={t('tutoring.scheduleSubtitle')} />
      <ScheduleBoard mode="tutoring" />
    </div>
  );
}
