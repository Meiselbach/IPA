import { useTranslation } from 'react-i18next';
import { Badge } from './ui';

const TONES = {
  ASSIGNED: 'amber',
  IN_PROGRESS: 'blue',
  COMPLETED: 'green',
  INCOMPLETE: 'gray',
  DRAFT: 'amber',
  PUBLISHED: 'green',
  ARCHIVED: 'gray',
  INVITED: 'amber',
  ACTIVE: 'green',
  DEACTIVATED: 'red',
  OPEN: 'green',
  CANCELLED: 'red',
} as const;

export function StatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  const tone = TONES[status as keyof typeof TONES] ?? 'gray';
  return <Badge tone={tone}>{t(`status.${status}`, { defaultValue: status })}</Badge>;
}

export const ASSIGNMENT_STATUSES = ['ASSIGNED', 'IN_PROGRESS', 'COMPLETED', 'INCOMPLETE'] as const;
