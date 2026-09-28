import { useCallback, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AssignmentHistory } from '../../components/AssignmentHistory';
import { StudentPicker } from '../../components/StudentPicker';
import { Card, CardHeader, EmptyState, PageHeader } from '../../components/ui';
import { P, useAuth } from '../../lib/auth';

export function TeacherFollowUpPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const [student, setStudent] = useState<{ id: string; name: string } | null>(null);
  const onSelect = useCallback((id: string | null, name: string) => setStudent(id ? { id, name } : null), []);

  return (
    <div>
      <PageHeader title={t('teaching.followUpTitle')} subtitle={t('teaching.followUpSubtitle')} />
      <div className="grid gap-8 xl:grid-cols-12">
        <Card className="p-6 xl:col-span-4">
          <StudentPicker selectedId={student?.id ?? null} onSelect={onSelect} />
        </Card>
        <Card className="xl:col-span-8">
          <CardHeader title={student?.name ?? t('common.selectStudent')} subtitle={t('teaching.onlyYourActivities')} />
          <div className="p-6">
            {student ? (
              <AssignmentHistory studentId={student.id} actions={{ canClose: can(P.assignmentsCloseTaught, P.assignmentsCloseAll) }} />
            ) : (
              <EmptyState>{t('common.selectStudent')}</EmptyState>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
