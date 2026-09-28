import { useTranslation } from 'react-i18next';
import { AssignmentHistory } from '../../components/AssignmentHistory';
import { Card, PageHeader } from '../../components/ui';

export function StudentHistoryPage() {
  const { t } = useTranslation();
  return (
    <div>
      <PageHeader title={t('student.historyTitle')} subtitle={t('student.historySubtitle')} />
      <Card className="p-6">
        <AssignmentHistory />
      </Card>
    </div>
  );
}
