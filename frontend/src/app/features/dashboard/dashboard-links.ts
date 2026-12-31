import { Role } from '../../core/auth/auth.models';
import {
  ADMISSION_ROLES,
  BRANCH_CREATOR_ROLES,
  CERTIFICATE_VIEW_ROLES,
  EXAM_RESULT_ROLES,
  EXAM_VIEW_ROLES,
  FEE_MANAGER_ROLES,
  FEE_VIEW_ROLES,
  HOMEWORK_ROLES,
  PROMOTION_ROLES,
  SETUP_ROLES,
  STUDENT_WRITER_ROLES,
  TIMETABLE_CONFIG_ROLES,
  TIMETABLE_MY_ROLES,
} from '../../core/auth/permissions';
import { IconName } from '../../core/ui/icon';

const STAFF: Role[] = [
  'school_owner',
  'management',
  'headmaster',
  'teacher',
  'accountant',
  'clerk',
];
const FAMILY: Role[] = ['parent', 'student'];
const FEE_USERS: Role[] = [...STAFF, ...FAMILY];
const USER_ADMINS: Role[] = ['super_admin', 'school_owner', 'management', 'headmaster'];

interface Target {
  roles: Role[];
  /** Module switch (Settings levels). The link is hidden while the module is off. */
  feature?: string;
}

/**
 * Who may open each screen. Mirrors the roleGuard and moduleGuard rules in app.routes.ts and the
 * roles in nav.ts. The backend enforces access; this only hides links the role cannot open.
 */
const TARGETS: Record<string, Target> = {
  '/schools': { roles: ['super_admin'] },
  '/branches': { roles: BRANCH_CREATOR_ROLES },
  '/users': { roles: USER_ADMINS },
  '/staff/leave': { roles: STAFF, feature: 'staff' },
  '/setup': { roles: SETUP_ROLES },
  '/staff': { roles: ['school_owner', 'management', 'headmaster'], feature: 'staff' },
  '/audit': { roles: ['school_owner', 'management'] },
  '/admissions/new': { roles: ADMISSION_ROLES, feature: 'admissions' },
  '/exams/marks': { roles: EXAM_VIEW_ROLES, feature: 'exams' },
  '/certificates': { roles: CERTIFICATE_VIEW_ROLES, feature: 'extras' },
  '/certificates/new': { roles: CERTIFICATE_VIEW_ROLES, feature: 'extras' },
  '/students': { roles: STAFF, feature: 'students' },
  '/students/new': { roles: STUDENT_WRITER_ROLES, feature: 'students' },
  '/promotion': { roles: PROMOTION_ROLES, feature: 'students' },
  '/admissions': { roles: ADMISSION_ROLES, feature: 'admissions' },
  '/attendance': { roles: [...STAFF, ...FAMILY], feature: 'attendance' },
  '/notices': { roles: [...STAFF, ...FAMILY], feature: 'notices' },
  '/fees': { roles: FEE_USERS, feature: 'fees' },
  '/fees/reminders': { roles: FEE_VIEW_ROLES, feature: 'fees' },
  '/fees/late-fees': { roles: FEE_MANAGER_ROLES, feature: 'fees' },
  '/exams': { roles: EXAM_VIEW_ROLES, feature: 'exams' },
  '/results': { roles: EXAM_RESULT_ROLES, feature: 'exams' },
  '/timetable': { roles: TIMETABLE_CONFIG_ROLES, feature: 'timetable' },
  '/timetable/my': { roles: TIMETABLE_MY_ROLES, feature: 'timetable' },
  '/homework': { roles: HOMEWORK_ROLES, feature: 'homework' },
};

/** True when `role` may open `path` right now (role allowed and module switched on). */
export function canOpen(
  path: string,
  role: Role | undefined,
  isModuleOn: (feature: string) => boolean,
): boolean {
  const target = TARGETS[path];
  if (target === undefined || role === undefined) return false;
  return (
    target.roles.includes(role) && (target.feature === undefined || isModuleOn(target.feature))
  );
}

export interface PageLink {
  path: string;
  /** Translation key for the label. */
  labelKey: string;
  icon: IconName;
}

/** Screen behind each home-page stat card (the card links only when `canOpen` allows it). */
export const STAT_LINKS: Record<string, string> = {
  schools: '/schools',
  branches: '/branches',
  users: '/users',
  students: '/students',
  teachers: '/staff',
  classes: '/setup',
  staff: '/staff',
  sections: '/setup',
  absent_today: '/attendance',
  collected_month_paise: '/fees',
  attendance_today: '/attendance',
  staff_attendance_today: '/attendance',
  collected_today_paise: '/fees',
  dues_paise: '/fees',
  overdue_invoices: '/fees',
  open_admissions: '/admissions',
  my_sections: '/attendance',
  sections_unmarked: '/attendance',
  my_periods_today: '/timetable/my',
  my_homework: '/homework',
  not_enrolled: '/students',
  pending_leave: '/staff/leave',
  certificates_month: '/certificates',
};

export const STAT_ICONS: Record<string, IconName> = {
  schools: 'building',
  branches: 'building',
  users: 'user',
  students: 'users',
  teachers: 'cap',
  classes: 'building',
  staff: 'idcard',
  sections: 'dashboard',
  absent_today: 'user',
  collected_month_paise: 'chart',
  attendance_today: 'calendar',
  staff_attendance_today: 'idcard',
  collected_today_paise: 'wallet',
  dues_paise: 'receipt',
  overdue_invoices: 'history',
  open_admissions: 'idcard',
  my_sections: 'users',
  sections_unmarked: 'calendar',
  my_periods_today: 'calendar',
  my_homework: 'book',
  not_enrolled: 'users',
  pending_leave: 'idcard',
  certificates_month: 'cap',
};

export const STAT_GROUPS = ['people', 'academics', 'finance'] as const;

const ACADEMIC_STATS: ReadonlySet<string> = new Set([
  'classes',
  'sections',
  'absent_today',
  'my_sections',
  'sections_unmarked',
  'my_periods_today',
  'my_homework',
]);

/** The card a figure belongs on. */
export function statGroup(key: string): (typeof STAT_GROUPS)[number] {
  if (key.endsWith('_paise') || key === 'overdue_invoices') return 'finance';
  return ACADEMIC_STATS.has(key) ? 'academics' : 'people';
}

/** Stats where the value is "marked of total" and a total of 0 means nothing is marked yet. */
export const ATTENDANCE_STATS: ReadonlySet<string> = new Set([
  'attendance_today',
  'absent_today',
  'staff_attendance_today',
]);

/** Buttons that start a daily task. `path` decides who sees each one (`canOpen`). */
export const ACTIONS: (PageLink & { query?: Record<string, string>; only?: Role })[] = [
  { path: '/attendance', labelKey: 'app.dash.action.attendance', icon: 'calendar' },
  { path: '/students/new', labelKey: 'app.dash.action.student', icon: 'plus' },
  { path: '/fees', labelKey: 'app.dash.action.fee', icon: 'wallet', query: { tab: 'dues' } },
  { path: '/notices', labelKey: 'app.dash.action.notice', icon: 'megaphone', query: { new: '1' } },
  { path: '/admissions/new', labelKey: 'app.dash.action.enquiry', icon: 'idcard' },
  { path: '/exams/marks', labelKey: 'app.dash.action.marks', icon: 'book' },
  { path: '/timetable', labelKey: 'app.dash.action.timetable', icon: 'calendar' },
  { path: '/certificates/new', labelKey: 'app.dash.action.certificate', icon: 'cap' },
  { path: '/homework', labelKey: 'app.dash.action.homework', icon: 'book', only: 'teacher' },
  {
    path: '/timetable/my',
    labelKey: 'app.dash.action.myTimetable',
    icon: 'calendar',
    only: 'teacher',
  },
  {
    path: '/fees/reminders',
    labelKey: 'app.dash.action.reminders',
    icon: 'bell',
    only: 'accountant',
  },
  {
    path: '/fees/late-fees',
    labelKey: 'app.dash.action.lateFees',
    icon: 'history',
    only: 'accountant',
  },
];

/** Links on each child card for a parent or student. */
export const CHILD_LINKS: PageLink[] = [
  { path: '/attendance', labelKey: 'app.nav.attendance', icon: 'calendar' },
  { path: '/homework', labelKey: 'homework.nav', icon: 'book' },
  { path: '/fees', labelKey: 'app.nav.fees', icon: 'wallet' },
  { path: '/results', labelKey: 'exams.results.nav', icon: 'chart' },
  { path: '/timetable/my', labelKey: 'app.dash.action.myTimetable', icon: 'calendar' },
];

/** Where to go instead when the viewer may not open the first screen. */
export const LINK_FALLBACKS: Record<string, string> = {
  '/timetable/my': '/timetable',
  '/branches': '/students',
};

/** Screen behind a line of recent activity, by the first part of the audit action. */
export const ACTIVITY_LINKS: Record<string, string> = {
  admission: '/admissions',
  attendance: '/attendance',
  staff_attendance: '/attendance',
  certificate: '/certificates',
  exam: '/exams',
  fee: '/fees',
  leave: '/staff/leave',
  notice: '/notices',
  student: '/students',
  user: '/users',
};
