import { useTranslation } from 'react-i18next';
import { StudentRecord } from '../../components/StudentRecord';
import { PageHeader } from '../../components/ui';
import { useAuth } from '../../lib/auth';

export function StudentHistoryPage() {
  const { t } = useTranslation();
  const { me } = useAuth();
  if (!me) return null;
  return (
    <div>
      <PageHeader eyebrow={t('student.portal')} title={t('record.myTitle')} subtitle={t('record.mySubtitle')} />
      <StudentRecord studentId={me.id} />
    </div>
  );
}
