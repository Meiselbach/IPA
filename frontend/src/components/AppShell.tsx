import {
  BarChart3,
  BookOpen,
  CalendarClock,
  CalendarDays,
  ClipboardList,
  GraduationCap,
  History,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Settings,
  ShieldCheck,
  UserCircle,
  Users,
  X,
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
  short: string;
  icon: LucideIcon;
  any: string[];
  primary?: boolean;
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
        { to: '/app/student/schedule', label: t('nav.mySchedule'), short: t('nav.short.schedule'), icon: CalendarDays, any: [P.bookingsOwn], primary: true },
        { to: '/app/student/history', label: t('nav.myHistory'), short: t('nav.short.history'), icon: History, any: [P.recordsOwn], primary: true },
      ],
    },
    {
      title: t('nav.section.teaching'),
      items: [
        { to: '/app/teaching/schedule', label: t('nav.teachingSchedule'), short: t('nav.short.teaching'), icon: CalendarDays, any: [P.scheduleTaught], primary: true },
        { to: '/app/teaching/follow-up', label: t('nav.followUp'), short: t('nav.short.followUp'), icon: ClipboardList, any: [P.assignmentsViewTaught], primary: true },
        { to: '/app/activities', label: t('nav.myActivities'), short: t('nav.short.proposals'), icon: BookOpen, any: can(P.activitiesManageAll) ? [] : [P.activitiesManageOwn] },
      ],
    },
    {
      title: t('nav.section.tutoring'),
      items: [
        { to: '/app/tutoring/students', label: t('nav.tutees'), short: t('nav.short.students'), icon: Users, any: TUTOR_ACTIONS, primary: true },
        { to: '/app/tutoring/schedule', label: t('nav.tutoringSchedule'), short: t('nav.short.slots'), icon: CalendarDays, any: can(P.timetableManage) ? [] : TUTOR_ACTIONS, primary: true },
      ],
    },
    {
      title: t('nav.section.admin'),
      items: [
        { to: '/app/admin', label: t('nav.dashboard'), short: t('nav.short.dashboard'), icon: LayoutDashboard, any: can(P.usersView) ? [P.reportsAll] : [], primary: true },
        { to: '/app/admin/timetable', label: t('nav.timetable'), short: t('nav.short.timetable'), icon: CalendarClock, any: [P.timetableManage], primary: true },
        { to: '/app/admin/users', label: t('nav.users'), short: t('nav.short.users'), icon: Users, any: [P.usersView], primary: true },
        { to: '/app/admin/groups', label: t('nav.groups'), short: t('nav.short.groups'), icon: GraduationCap, any: [P.academicsManage] },
        { to: '/app/activities', label: t('nav.activities'), short: t('nav.short.proposals'), icon: BookOpen, any: [P.activitiesManageAll] },
        { to: '/app/admin/spaces', label: t('nav.spaces'), short: t('nav.short.spaces'), icon: MapPin, any: [P.spacesManage] },
        { to: '/app/admin/reports', label: t('nav.reports'), short: t('nav.short.reports'), icon: BarChart3, any: [P.reportsExport, P.recordsImport] },
        { to: '/app/admin/settings', label: t('nav.settings'), short: t('nav.short.settings'), icon: Settings, any: [P.schoolManage, P.rolesManage] },
        { to: '/app/admin/audit', label: t('nav.audit'), short: t('nav.short.audit'), icon: ShieldCheck, any: [P.auditView] },
      ],
    },
  ]
    .map((section) => ({ ...section, items: section.items.filter((item) => item.any.length > 0 && can(...item.any)) }))
    .filter((section) => section.items.length > 0);

  // Phones: the first primary destinations become a bottom tab bar; the rest stay in the menu.
  const tabs = sections.flatMap((s) => s.items.filter((i) => i.primary)).slice(0, 4);

  const onLogout = async () => {
    await logout();
    navigate(`/${me?.school.slug ?? ''}/login`, { replace: true });
  };

  const brand = (
    <div className="min-w-0">
      <p className="text-xl font-black italic tracking-tighter text-white">
        IPA <span className="font-light not-italic text-gray-400">{t('app.shortName')}</span>
      </p>
      <p className="mt-0.5 truncate text-[11px] font-bold uppercase tracking-widest text-[var(--color-brand)]">{me?.school.name}</p>
    </div>
  );

  const sidebar = (
    <nav aria-label={t('nav.main')} className="flex h-full flex-col">
      <div className="flex items-center justify-between gap-2 border-b border-white/10 p-5 lg:p-6">
        {brand}
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="flex h-10 w-10 items-center justify-center rounded-xl text-gray-300 hover:bg-white/10 lg:hidden"
          aria-label={t('common.close')}
        >
          <X className="h-5 w-5" aria-hidden />
        </button>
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
                      `flex min-h-11 items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-bold transition-colors ${
                        isActive ? 'bg-[var(--color-brand)] text-white shadow-lg shadow-black/20' : 'text-gray-300 hover:bg-white/10 hover:text-white'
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
      <div className="space-y-1 border-t border-white/10 p-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <NavLink
          to="/app/account"
          onClick={() => setOpen(false)}
          className="flex min-h-11 items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-bold text-gray-300 hover:bg-white/10 hover:text-white"
        >
          <UserCircle className="h-4 w-4" aria-hidden />
          <span className="truncate">{me?.full_name}</span>
        </NavLink>
        <button
          type="button"
          onClick={onLogout}
          className="flex min-h-11 w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-bold text-red-300 hover:bg-red-500/10"
        >
          <LogOut className="h-4 w-4" aria-hidden />
          {t('auth.logout')}
        </button>
      </div>
    </nav>
  );

  return (
    <div className="min-h-dvh lg:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:p-2">
        {t('nav.skipToContent')}
      </a>
      <aside className="hidden w-64 shrink-0 bg-[var(--color-sidebar)] lg:fixed lg:inset-y-0 lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 bg-black/40 lg:hidden" onClick={() => setOpen(false)}>
          <aside className="h-full w-[min(20rem,85vw)] bg-[var(--color-sidebar)] shadow-2xl" onClick={(e) => e.stopPropagation()}>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="min-w-0 flex-1 lg:ml-64">
        <header className="sticky top-0 z-30 border-b border-gray-200/70 bg-white/90 pt-[env(safe-area-inset-top)] backdrop-blur">
          <div className="flex items-center justify-between gap-2 px-3 py-2 sm:px-4 lg:px-10 lg:py-3">
            <button type="button" className="flex h-11 w-11 items-center justify-center rounded-xl text-gray-700 hover:bg-gray-100 lg:hidden" onClick={() => setOpen(true)} aria-label={t('nav.openMenu')}>
              <Menu className="h-5 w-5" aria-hidden />
            </button>
            <p className="min-w-0 flex-1 truncate text-sm font-black text-gray-900 lg:hidden">{me?.school.name}</p>
            <p className="hidden text-xs font-black uppercase tracking-widest text-gray-500 lg:block">
              {new Intl.DateTimeFormat(document.documentElement.lang, { dateStyle: 'full' }).format(new Date())}
            </p>
            <NotificationBell />
          </div>
        </header>
        <main id="main" className={`mx-auto w-full max-w-[1400px] p-4 sm:p-6 lg:p-10 ${tabs.length > 1 ? 'pb-28 lg:pb-10' : ''}`}>
          <Outlet />
        </main>
      </div>
      {tabs.length > 1 && (
        <nav
          aria-label={t('nav.quick')}
          className="fixed inset-x-0 bottom-0 z-30 border-t border-gray-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden"
        >
          <ul className="grid auto-cols-fr grid-flow-col">
            {tabs.map((item) => (
              <li key={item.to + item.short}>
                <NavLink
                  to={item.to}
                  end
                  className={({ isActive }) =>
                    `flex min-h-14 flex-col items-center justify-center gap-0.5 px-1 text-[11px] font-bold ${
                      isActive ? 'text-[var(--color-brand)]' : 'text-gray-500'
                    }`
                  }
                >
                  {({ isActive }) => (
                    <>
                      <span className={`flex h-7 w-12 items-center justify-center rounded-full ${isActive ? 'bg-[color-mix(in_srgb,var(--color-brand)_14%,white)]' : ''}`}>
                        <item.icon className="h-5 w-5" aria-hidden />
                      </span>
                      <span className="max-w-full truncate">{item.short}</span>
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </div>
  );
}
