import { useCallback, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AssignmentHistory } from '../../components/AssignmentHistory';
import { StudentPicker } from '../../components/StudentPicker';
import { Card, CardHeader, EmptyState, PageHeader } from '../../components/ui';
import { P, useAuth } from '../../lib/auth';

export function TutorStudentsPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const [student, setStudent] = useState<{ id: string; name: string; isTutee: boolean } | null>(null);
  const onSelect = useCallback(
    (id: string | null, name: string, isTutee: boolean) => setStudent(id ? { id, name, isTutee } : null),
    [],
  );

  return (
    <div>
      <PageHeader title={t('tutoring.studentsTitle')} subtitle={t('tutoring.studentsSubtitle')} />
      <div className="grid gap-8 xl:grid-cols-12">
        <Card className="p-6 xl:col-span-4">
          <StudentPicker selectedId={student?.id ?? null} onSelect={onSelect} withGroupFilter />
        </Card>
        <Card className="xl:col-span-8">
          <CardHeader title={student?.name ?? t('common.selectStudent')} subtitle={student && !student.isTutee ? t('tutoring.notYourGroup') : undefined} />
          <div className="p-6">
            {student ? (
              <AssignmentHistory
                studentId={student.id}
                actions={{
                  // Everyone in the school is visible; actions only for the tutor's own group.
                  canStart: can(P.assignmentsStartAll) || (student.isTutee && can(P.assignmentsStartGroup)),
                  canClose: can(P.assignmentsCloseAll),
                }}
              />
            ) : (
              <EmptyState>{t('common.selectStudent')}</EmptyState>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
