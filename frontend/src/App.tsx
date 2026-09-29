import { lazy, Suspense, type ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router';
import { AppShell } from './components/AppShell';
import { Spinner } from './components/ui';
import { ActivatePage } from './features/auth/ActivatePage';
import { ForgotPasswordPage } from './features/auth/ForgotPasswordPage';
import { LoginPage } from './features/auth/LoginPage';
import { PublicLayout } from './features/auth/PublicLayout';
import { ResetPasswordPage } from './features/auth/ResetPasswordPage';
import { SchoolPickerPage } from './features/auth/SchoolPickerPage';
import { homePath, P, TUTOR_ACTIONS, useAuth } from './lib/auth';
import { prefs } from './lib/prefs';

// Each screen is loaded when first opened (smaller download on phones).
const AccountPage = lazy(() => import('./features/account/AccountPage').then((m) => ({ default: m.AccountPage })));
const ActivitiesPage = lazy(() => import('./features/admin/ActivitiesPage').then((m) => ({ default: m.ActivitiesPage })));
const AuditPage = lazy(() => import('./features/admin/AuditPage').then((m) => ({ default: m.AuditPage })));
const DashboardPage = lazy(() => import('./features/admin/DashboardPage').then((m) => ({ default: m.DashboardPage })));
const GroupsPage = lazy(() => import('./features/admin/GroupsPage').then((m) => ({ default: m.GroupsPage })));
const ReportsPage = lazy(() => import('./features/admin/ReportsPage').then((m) => ({ default: m.ReportsPage })));
const SettingsPage = lazy(() => import('./features/admin/SettingsPage').then((m) => ({ default: m.SettingsPage })));
const SpacesPage = lazy(() => import('./features/admin/SpacesPage').then((m) => ({ default: m.SpacesPage })));
const TimetablePage = lazy(() => import('./features/admin/TimetablePage').then((m) => ({ default: m.TimetablePage })));
const UsersPage = lazy(() => import('./features/admin/UsersPage').then((m) => ({ default: m.UsersPage })));
const StudentHistoryPage = lazy(() => import('./features/student/StudentHistoryPage').then((m) => ({ default: m.StudentHistoryPage })));
const StudentSchedulePage = lazy(() => import('./features/student/StudentSchedulePage').then((m) => ({ default: m.StudentSchedulePage })));
const TeacherFollowUpPage = lazy(() => import('./features/teaching/TeacherFollowUpPage').then((m) => ({ default: m.TeacherFollowUpPage })));
const TeacherSchedulePage = lazy(() => import('./features/teaching/TeacherSchedulePage').then((m) => ({ default: m.TeacherSchedulePage })));
const TutorSchedulePage = lazy(() => import('./features/tutoring/TutorSchedulePage').then((m) => ({ default: m.TutorSchedulePage })));
const TutorStudentsPage = lazy(() => import('./features/tutoring/TutorStudentsPage').then((m) => ({ default: m.TutorStudentsPage })));

function RootRedirect() {
  const { me, loading, can } = useAuth();
  if (loading) return <Spinner />;
  if (me) return <Navigate to={homePath(can)} replace />;
  const school = prefs.lastSchool();
  return <Navigate to={school ? `/${school}/login` : '/schools'} replace />;
}

function RequireAuth() {
  const { me, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner />;
  if (!me) {
    const school = prefs.lastSchool();
    return <Navigate to={school ? `/${school}/login` : '/schools'} replace state={{ from: location.pathname }} />;
  }
  return <AppShell />;
}

function Page({ children }: { children: ReactNode }) {
  return <Suspense fallback={<Spinner />}>{children}</Suspense>;
}

function Guard({ any, children }: { any: string[]; children: ReactNode }) {
  const { can } = useAuth();
  return can(...any) ? <Page>{children}</Page> : <Navigate to="/app" replace />;
}

function AppHome() {
  const { can } = useAuth();
  return <Navigate to={homePath(can)} replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<RootRedirect />} />
        <Route path="/schools" element={<SchoolPickerPage />} />
        <Route path="/app" element={<RequireAuth />}>
          <Route index element={<AppHome />} />
          <Route path="account" element={<Page><AccountPage /></Page>} />
          <Route path="student/schedule" element={<Guard any={[P.bookingsOwn]}><StudentSchedulePage /></Guard>} />
          <Route path="student/history" element={<Guard any={[P.recordsOwn]}><StudentHistoryPage /></Guard>} />
          <Route path="teaching/schedule" element={<Guard any={[P.scheduleTaught]}><TeacherSchedulePage /></Guard>} />
          <Route path="teaching/follow-up" element={<Guard any={[P.assignmentsViewTaught]}><TeacherFollowUpPage /></Guard>} />
          <Route path="tutoring/schedule" element={<Guard any={[P.scheduleAll]}><TutorSchedulePage /></Guard>} />
          <Route path="tutoring/students" element={<Guard any={[...TUTOR_ACTIONS, P.studentsEdit]}><TutorStudentsPage /></Guard>} />
          <Route path="activities" element={<Guard any={[P.activitiesManageOwn, P.activitiesManageAll]}><ActivitiesPage /></Guard>} />
          <Route path="admin" element={<Guard any={[P.reportsAll]}><DashboardPage /></Guard>} />
          <Route path="admin/timetable" element={<Guard any={[P.timetableManage]}><TimetablePage /></Guard>} />
          <Route path="admin/users" element={<Guard any={[P.usersView]}><UsersPage /></Guard>} />
          <Route path="admin/groups" element={<Guard any={[P.academicsManage, P.groupsViewAll]}><GroupsPage /></Guard>} />
          <Route path="admin/spaces" element={<Guard any={[P.spacesManage]}><SpacesPage /></Guard>} />
          <Route path="admin/reports" element={<Guard any={[P.reportsExport, P.recordsImport]}><ReportsPage /></Guard>} />
          <Route path="admin/settings" element={<Guard any={[P.schoolManage, P.rolesManage]}><SettingsPage /></Guard>} />
          <Route path="admin/audit" element={<Guard any={[P.auditView]}><AuditPage /></Guard>} />
          <Route path="*" element={<Navigate to="/app" replace />} />
        </Route>
        <Route path="/:school" element={<PublicLayout />}>
          <Route index element={<Navigate to="login" replace />} />
          <Route path="login" element={<LoginPage />} />
          <Route path="activate" element={<ActivatePage />} />
          <Route path="forgot-password" element={<ForgotPasswordPage />} />
          <Route path="reset-password" element={<ResetPasswordPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
