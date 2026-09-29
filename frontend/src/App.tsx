import type { ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router';
import { AppShell } from './components/AppShell';
import { Spinner } from './components/ui';
import { AccountPage } from './features/account/AccountPage';
import { ActivitiesPage } from './features/admin/ActivitiesPage';
import { AuditPage } from './features/admin/AuditPage';
import { DashboardPage } from './features/admin/DashboardPage';
import { GroupsPage } from './features/admin/GroupsPage';
import { ReportsPage } from './features/admin/ReportsPage';
import { SettingsPage } from './features/admin/SettingsPage';
import { SpacesPage } from './features/admin/SpacesPage';
import { UsersPage } from './features/admin/UsersPage';
import { ActivatePage } from './features/auth/ActivatePage';
import { ForgotPasswordPage } from './features/auth/ForgotPasswordPage';
import { LoginPage } from './features/auth/LoginPage';
import { PublicLayout } from './features/auth/PublicLayout';
import { ResetPasswordPage } from './features/auth/ResetPasswordPage';
import { SchoolPickerPage } from './features/auth/SchoolPickerPage';
import { StudentHistoryPage } from './features/student/StudentHistoryPage';
import { StudentSchedulePage } from './features/student/StudentSchedulePage';
import { TeacherFollowUpPage } from './features/teaching/TeacherFollowUpPage';
import { SchoolSchedulePage, TeacherSchedulePage } from './features/teaching/TeacherSchedulePage';
import { TutorAssignPage } from './features/tutoring/TutorAssignPage';
import { TutorSchedulePage } from './features/tutoring/TutorSchedulePage';
import { TutorStudentsPage } from './features/tutoring/TutorStudentsPage';
import { homePath, P, TUTOR_ACTIONS, useAuth } from './lib/auth';
import { prefs } from './lib/prefs';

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

function Guard({ any, children }: { any: string[]; children: ReactNode }) {
  const { can } = useAuth();
  return can(...any) ? <>{children}</> : <Navigate to="/app" replace />;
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
          <Route path="account" element={<AccountPage />} />
          <Route path="student/schedule" element={<Guard any={[P.enrollmentsSelf]}><StudentSchedulePage /></Guard>} />
          <Route path="student/history" element={<Guard any={[P.assignmentsViewOwn]}><StudentHistoryPage /></Guard>} />
          <Route path="teaching/schedule" element={<Guard any={[P.scheduleTaught]}><TeacherSchedulePage /></Guard>} />
          <Route path="teaching/follow-up" element={<Guard any={[P.assignmentsViewTaught]}><TeacherFollowUpPage /></Guard>} />
          <Route path="tutoring/schedule" element={<Guard any={[...TUTOR_ACTIONS, P.scheduleGroup]}><TutorSchedulePage /></Guard>} />
          <Route path="tutoring/students" element={<Guard any={[...TUTOR_ACTIONS, P.assignmentsViewGroup]}><TutorStudentsPage /></Guard>} />
          <Route path="tutoring/assign" element={<Guard any={[P.assignmentsCreateGroup, P.assignmentsStartGroup]}><TutorAssignPage /></Guard>} />
          <Route path="activities" element={<Guard any={[P.activitiesManageOwn, P.activitiesManageAll]}><ActivitiesPage /></Guard>} />
          <Route path="admin" element={<Guard any={[P.reportsAll]}><DashboardPage /></Guard>} />
          <Route path="admin/schedule" element={<Guard any={[P.scheduleAll]}><SchoolSchedulePage /></Guard>} />
          <Route path="admin/users" element={<Guard any={[P.usersView]}><UsersPage /></Guard>} />
          <Route path="admin/groups" element={<Guard any={[P.academicsManage, P.groupsViewAll]}><GroupsPage /></Guard>} />
          <Route path="admin/spaces" element={<Guard any={[P.spacesManage]}><SpacesPage /></Guard>} />
          <Route path="admin/reports" element={<Guard any={[P.reportsAll, P.reportsExport]}><ReportsPage /></Guard>} />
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
