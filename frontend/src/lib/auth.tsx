import { useQuery, useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from 'react';
import { api, ApiError, onUnauthorized, unwrap, type Schemas } from '../api/client';
import { changeLanguage, isLanguage } from '../i18n';
import { prefs } from './prefs';

export type Me = Schemas['MeOut'];

interface AuthValue {
  me: Me | null;
  loading: boolean;
  can: (...permissions: string[]) => boolean;
  logout: () => Promise<void>;
  setMe: (me: Me | null) => void;
}

const AuthContext = createContext<AuthValue | null>(null);

async function fetchMe(): Promise<Me | null> {
  try {
    return unwrap(await api.GET('/api/v1/auth/me'));
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ['me'], queryFn: fetchMe, staleTime: 60_000, retry: false });
  const me = query.data ?? null;

  const setMe = useCallback(
    (value: Me | null) => {
      if (value === null) {
        // Drop every cached personal record (shared computers) but keep the `me` query
        // itself, so its observers are not orphaned while a request is in flight.
        void queryClient.cancelQueries({ predicate: (q) => q.queryKey[0] !== 'me' });
        queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' });
      }
      queryClient.setQueryData(['me'], value);
      if (value) {
        prefs.setLastSchool(value.school.slug);
        if (isLanguage(value.preferred_language)) changeLanguage(value.preferred_language);
        document.documentElement.style.setProperty('--color-brand', value.school.primary_color);
      }
    },
    [queryClient],
  );

  useEffect(() => {
    if (me) {
      prefs.setLastSchool(me.school.slug);
      document.documentElement.style.setProperty('--color-brand', me.school.primary_color);
    }
  }, [me]);

  useEffect(() => onUnauthorized(() => setMe(null)), [setMe]);

  const value = useMemo<AuthValue>(() => {
    const permissions = new Set(me?.permissions ?? []);
    return {
      me,
      loading: query.isPending,
      can: (...wanted: string[]) => wanted.some((p) => permissions.has(p)),
      logout: async () => {
        try {
          await api.POST('/api/v1/auth/logout');
        } finally {
          setMe(null);
        }
      },
      setMe,
    };
  }, [me, query.isPending, setMe]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}

/** Permission codes mirrored from backend ipa/core/permissions.py (display logic only). */
export const P = {
  schoolManage: 'school.manage',
  rolesManage: 'roles.manage',
  auditView: 'audit.view.all',
  usersView: 'users.view.all',
  usersManage: 'users.manage.all',
  academicsManage: 'academics.manage.all',
  groupsViewGroup: 'groups.view.group',
  groupsViewAll: 'groups.view.all',
  studentsEdit: 'students.edit.all',
  spacesManage: 'spaces.manage.all',
  spaceAccessGroup: 'space_access.manage.group',
  spaceAccessAll: 'space_access.manage.all',
  activitiesView: 'activities.view',
  activitiesManageOwn: 'activities.manage.own',
  activitiesManageAll: 'activities.manage.all',
  activitiesStart: 'activities.start',
  assignmentsViewOwn: 'assignments.view.own',
  assignmentsViewTaught: 'assignments.view.taught',
  assignmentsViewGroup: 'assignments.view.group',
  assignmentsViewAll: 'assignments.view.all',
  assignmentsCreateTaught: 'assignments.create.taught',
  assignmentsCreateAll: 'assignments.create.all',
  assignmentsCloseTaught: 'assignments.close.taught',
  assignmentsCloseAll: 'assignments.close.all',
  bookingsOwn: 'bookings.manage.own',
  bookingsGroup: 'bookings.manage.group',
  bookingsAll: 'bookings.manage.all',
  attendanceTaught: 'attendance.mark.taught',
  attendanceAll: 'attendance.mark.all',
  scheduleTaught: 'schedule.view.taught',
  scheduleAll: 'schedule.view.all',
  timetableManage: 'timetable.manage.all',
  recordsOwn: 'records.view.own',
  recordsGroup: 'records.view.group',
  recordsAll: 'records.view.all',
  recordsImport: 'records.import.all',
  reportsAll: 'reports.view.all',
  reportsExport: 'reports.export.all',
} as const;

/** Tutor tools: acting on students of one's own group (visibility itself is school-wide). */
export const TUTOR_ACTIONS = [P.spaceAccessGroup, P.bookingsGroup, P.recordsGroup];

/** First page a user should land on, based on what they can do. */
export function homePath(can: AuthValue['can']): string {
  if (can(P.usersView)) return '/app/admin';
  if (can(...TUTOR_ACTIONS)) return '/app/tutoring/students';
  if (can(P.scheduleTaught)) return '/app/teaching/schedule';
  if (can(P.bookingsOwn)) return '/app/student/schedule';
  return '/app/account';
}
