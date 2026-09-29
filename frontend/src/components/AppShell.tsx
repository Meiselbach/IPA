import {
  BarChart3,
  BookOpen,
  CalendarDays,
  ClipboardList,
  FileText,
  GraduationCap,
  History,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Settings,
  ShieldCheck,
  Send,
  UserCircle,
  Users,
  type LucideIcon,
} from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, Outlet, useNavigate } from 'react-router';
import { P, TUTOR_ACTIONS, useAuth } from '../lib/auth';
import { NotificationBell } from './NotificationBell';

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  any: string[];
}

interface NavSection {
  title: string;
  items: NavItem[];
}

export function AppShell() {
  const { t } = useTranslation();
  const { me, can, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  const sections: NavSection[] = [
    {
      title: t('nav.section.student'),
      items: [
        { to: '/app/student/schedule', label: t('nav.mySchedule'), icon: CalendarDays, any: [P.enrollmentsSelf] },
        { to: '/app/student/history', label: t('nav.myHistory'), icon: History, any: [P.assignmentsViewOwn] },
      ],
    },
    {
      title: t('nav.section.teaching'),
      items: [
        { to: '/app/teaching/schedule', label: t('nav.teachingSchedule'), icon: CalendarDays, any: [P.scheduleTaught] },
        { to: '/app/teaching/follow-up', label: t('nav.followUp'), icon: ClipboardList, any: [P.assignmentsViewTaught] },
        { to: '/app/activities', label: t('nav.myActivities'), icon: BookOpen, any: can(P.activitiesManageAll) ? [] : [P.activitiesManageOwn] },
      ],
    },
    {
      title: t('nav.section.tutoring'),
      items: [
        { to: '/app/tutoring/schedule', label: t('nav.tutoringSchedule'), icon: CalendarDays, any: [...TUTOR_ACTIONS, P.scheduleGroup] },
        { to: '/app/tutoring/students', label: t('nav.tutees'), icon: Users, any: [...TUTOR_ACTIONS, P.assignmentsViewGroup] },
        { to: '/app/tutoring/assign', label: t('nav.assign'), icon: Send, any: [P.assignmentsCreateGroup] },
      ],
    },
    {
      title: t('nav.section.admin'),
      items: [
        { to: '/app/admin', label: t('nav.dashboard'), icon: LayoutDashboard, any: [P.reportsAll] },
        { to: '/app/admin/schedule', label: t('nav.schoolSchedule'), icon: CalendarDays, any: can(...TUTOR_ACTIONS) ? [] : [P.scheduleAll] },
        { to: '/app/admin/users', label: t('nav.users'), icon: Users, any: [P.usersView] },
        { to: '/app/admin/groups', label: t('nav.groups'), icon: GraduationCap, any: [P.academicsManage] },
        { to: '/app/activities', label: t('nav.activities'), icon: BookOpen, any: [P.activitiesManageAll] },
        { to: '/app/admin/spaces', label: t('nav.spaces'), icon: MapPin, any: [P.spacesManage] },
        { to: '/app/admin/reports', label: t('nav.reports'), icon: BarChart3, any: [P.reportsAll, P.reportsExport] },
        { to: '/app/admin/settings', label: t('nav.settings'), icon: Settings, any: [P.schoolManage, P.rolesManage] },
        { to: '/app/admin/audit', label: t('nav.audit'), icon: ShieldCheck, any: [P.auditView] },
      ],
    },
  ]
    .map((section) => ({ ...section, items: section.items.filter((item) => item.any.length > 0 && can(...item.any)) }))
    .filter((section) => section.items.length > 0);

  const onLogout = async () => {
    await logout();
    navigate(`/${me?.school.slug ?? ''}/login`, { replace: true });
  };

  const sidebar = (
    <nav aria-label={t('nav.main')} className="flex h-full flex-col">
      <div className="border-b border-white/10 p-6">
        <p className="text-2xl font-black italic tracking-tighter text-white">
          IPA <span className="font-light not-italic text-gray-400">{t('app.shortName')}</span>
        </p>
        <p className="mt-1 truncate text-xs font-bold uppercase tracking-widest" style={{ color: 'var(--color-brand)' }}>
          {me?.school.name}
        </p>
      </div>
      <div className="flex-1 space-y-6 overflow-y-auto p-4">
        {sections.map((section) => (
          <div key={section.title}>
            <p className="mb-2 px-3 text-[10px] font-black uppercase tracking-widest text-gray-500">{section.title}</p>
            <ul className="space-y-1">
              {section.items.map((item) => (
                <li key={item.to + item.label}>
                  <NavLink
                    to={item.to}
                    end
                    onClick={() => setOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-bold transition-colors ${
                        isActive ? 'bg-indigo-600 text-white' : 'text-gray-300 hover:bg-white/10 hover:text-white'
                      }`
                    }
                  >
                    <item.icon className="h-4 w-4" aria-hidden />
                    {item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="space-y-1 border-t border-white/10 p-4">
        <NavLink
          to="/app/account"
          onClick={() => setOpen(false)}
          className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-bold text-gray-300 hover:bg-white/10 hover:text-white"
        >
          <UserCircle className="h-4 w-4" aria-hidden />
          <span className="truncate">{me?.full_name}</span>
        </NavLink>
        <button
          type="button"
          onClick={onLogout}
          className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-bold text-red-300 hover:bg-red-500/10"
        >
          <LogOut className="h-4 w-4" aria-hidden />
          {t('auth.logout')}
        </button>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen lg:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:p-2">
        {t('nav.skipToContent')}
      </a>
      <aside className="hidden w-64 shrink-0 bg-[var(--color-sidebar)] lg:fixed lg:inset-y-0 lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" onClick={() => setOpen(false)}>
          <aside className="h-full w-64 bg-[var(--color-sidebar)]" onClick={(e) => e.stopPropagation()}>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="flex-1 lg:ml-64">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-gray-100 bg-white/90 px-4 py-3 backdrop-blur lg:px-10">
          <button type="button" className="rounded-lg p-2 lg:hidden" onClick={() => setOpen(true)} aria-label={t('nav.openMenu')}>
            <Menu className="h-5 w-5" aria-hidden />
          </button>
          <p className="hidden text-xs font-black uppercase tracking-widest text-indigo-600 lg:block">
            <FileText className="mr-2 inline h-4 w-4" aria-hidden />
            {new Intl.DateTimeFormat(document.documentElement.lang, { dateStyle: 'full' }).format(new Date())}
          </p>
          <NotificationBell />
        </header>
        <main id="main" className="p-4 lg:p-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
