import { useTranslation } from 'react-i18next';
import { Badge } from './ui';

type Tone = 'gray' | 'amber' | 'blue' | 'green' | 'red' | 'indigo' | 'brand';

const TONES: Record<string, Tone> = {
  // assignments: En curs / Finalitzada / Tancada
  'assignment.IN_PROGRESS': 'blue',
  'assignment.COMPLETED': 'green',
  'assignment.INCOMPLETE': 'gray',
  // proposals: Esborrany / Presentada / En curs / Acabada
  'activity.DRAFT': 'amber',
  'activity.PROPOSED': 'indigo',
  'activity.IN_PROGRESS': 'blue',
  'activity.COMPLETED': 'gray',
  // accounts
  'user.INVITED': 'amber',
  'user.ACTIVE': 'green',
  'user.DEACTIVATED': 'red',
};

/** Status label; `kind` disambiguates statuses that exist on several objects. */
export function StatusBadge({ status, kind = 'assignment' }: { status: string; kind?: 'assignment' | 'activity' | 'user' }) {
  const { t } = useTranslation();
  const tone = TONES[`${kind}.${status}`] ?? 'gray';
  return <Badge tone={tone}>{t(`status.${kind}.${status}`, { defaultValue: status })}</Badge>;
}

export const ASSIGNMENT_STATUSES = ['IN_PROGRESS', 'COMPLETED', 'INCOMPLETE'] as const;
export const ACTIVITY_STATUSES = ['DRAFT', 'PROPOSED', 'IN_PROGRESS', 'COMPLETED'] as const;
