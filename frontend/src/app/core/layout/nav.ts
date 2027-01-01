import { Role } from '../auth/auth.models';
import {
  ADMISSION_ROLES,
  AUTOMATION_VIEW_ROLES,
  CERTIFICATE_VIEW_ROLES,
  EXAM_VIEW_ROLES,
  LIBRARY_CATALOGUE_ROLES,
  HOMEWORK_ROLES,
  PRIVACY_ADMIN_ROLES,
  PROMOTION_ROLES,
  STAFF_PAGE_ROLES,
  TIMETABLE_CONFIG_ROLES,
  TIMETABLE_MY_ROLES,
  EXAM_CONFIG_ROLES,
  STAFF_DIRECTORY_ROLES,
  PAYROLL_ROLES,
  PAYSLIP_ROLES,
  FEE_VIEW_ROLES,
  FEE_MANAGER_ROLES,
  FEE_PAY_ROLES,
  LIBRARY_MANAGE_ROLES,
  LIBRARY_MY_LOAN_ROLES,
  DASHBOARD_VIEWS,
} from '../auth/permissions';
import { LEGAL_LINKS } from '../legal/legal-links';
import { IconName } from '../ui/icon';

export type NavGroupKey =
  'people' | 'academics' | 'finance' | 'communication' | 'campus' | 'admin' | 'account' | 'legal';

/** Sidebar sections in display order. An item without a group sits above them all. */
export const NAV_GROUPS: NavGroupKey[] = [
  'people',
  'academics',
  'finance',
  'communication',
  'campus',
  'admin',
  'account',
  'legal',
];

/** A screen under a menu entry. Omit `roles` when everyone who sees the entry may open it. */
export interface NavChild {
  path: string;
  labelKey: string;
  roles?: Role[];
}

export interface NavItem {
  group?: NavGroupKey;
  /** Two or more of these make the entry a folding group in the menu. */
  children?: NavChild[];
  label: string;
  path: string;
  icon: IconName;
  /** Roles that see this item. Omit for everyone. */
  roles?: Role[];
  /** Module not built yet: shown greyed out, not clickable. */
  soon?: boolean;
  /** Show the unread-notices count next to the label. */
  unreadBadge?: boolean;
  /** Show the unread in-app alerts count next to the label (parents and students). */
  alertBadge?: boolean;
  /** Translation key for the label (falls back to `label`). */
  labelKey?: string;
  /** Module switch from /settings/levels; the item is hidden when the server says it is off. */
  feature?: string;
}

const STAFF: Role[] = [
  'school_owner',
  'management',
  'headmaster',
  'teacher',
  'accountant',
  'clerk',
];
const MANAGERS: Role[] = ['school_owner', 'management', 'headmaster'];
const SCHOOL_USERS: Role[] = [...STAFF, 'parent', 'student'];
const FEE_USERS: Role[] = [
  'school_owner',
  'management',
  'accountant',
  'clerk',
  'headmaster',
  'parent',
  'student',
];
const USER_ADMINS: Role[] = ['super_admin', ...MANAGERS];

/** Sidebar navigation. When a module ships, remove its `soon` flag. */
const VIEWABLE: Role[] = [
  'management',
  'headmaster',
  'teacher',
  'accountant',
  'clerk',
  'parent',
  'student',
];

/** One menu entry per lower role, shown to the roles that may open that dashboard. */
const ROLE_DASHBOARDS: NavItem[] = VIEWABLE.map((role) => ({
  label: `${role} dashboard`,
  labelKey: `app.view.${role}`,
  path: `/overview/${role}`,
  icon: 'dashboard',
  roles: (Object.keys(DASHBOARD_VIEWS) as Role[]).filter((viewer) =>
    DASHBOARD_VIEWS[viewer]?.includes(role),
  ),
}));

/** The legal pages as their own menu module, for every role. */
const LEGAL_ITEMS: NavItem[] = LEGAL_LINKS.map((link) => ({
  label: link.path.slice(1),
  labelKey: link.key,
  path: `/legal${link.path}`,
  icon: 'lock',
  group: 'legal',
}));

export const NAV_ITEMS: NavItem[] = [
  { label: 'Overview', labelKey: 'app.nav.overview', path: '/', icon: 'dashboard' },
  ...ROLE_DASHBOARDS,
  {
    label: 'Student records',
    labelKey: 'app.nav.students',
    path: '/students',
    group: 'people',
    icon: 'users',
    feature: 'students',
  },
  {
    label: 'Admissions',
    labelKey: 'admissions.nav',
    path: '/admissions',
    group: 'people',
    icon: 'idcard',
    roles: ADMISSION_ROLES,
    feature: 'admissions',
  },
  {
    label: 'Year-end promotion',
    labelKey: 'promotion.nav',
    path: '/promotion',
    group: 'people',
    icon: 'sparkle',
    roles: PROMOTION_ROLES,
    feature: 'students',
  },
  {
    label: 'Attendance',
    labelKey: 'app.nav.attendance',
    path: '/attendance',
    group: 'academics',
    icon: 'calendar',
    roles: [...STAFF, 'parent', 'student'],
    feature: 'attendance',
  },
  {
    label: 'Exams',
    labelKey: 'exams.nav',
    path: '/exams',
    children: [
      { path: '/exams', labelKey: 'exams.nav.setup', roles: EXAM_CONFIG_ROLES },
      { path: '/exams/marks', labelKey: 'exams.nav.marks', roles: EXAM_VIEW_ROLES },
      { path: '/exams/aspects', labelKey: 'exams.nav.aspects', roles: EXAM_VIEW_ROLES },
      { path: '/exams/class-summary', labelKey: 'exams.nav.summary', roles: EXAM_VIEW_ROLES },
    ],
    group: 'academics',
    icon: 'book',
    roles: EXAM_VIEW_ROLES,
    feature: 'exams',
  },
  {
    label: 'Results',
    labelKey: 'exams.results.nav',
    path: '/results',
    group: 'academics',
    icon: 'chart',
    roles: ['parent', 'student'],
    feature: 'exams',
  },
  {
    label: 'Timetable',
    labelKey: 'timetable.nav',
    path: '/timetable',
    group: 'academics',
    icon: 'calendar',
    roles: TIMETABLE_CONFIG_ROLES,
    feature: 'timetable',
  },
  {
    label: 'My timetable',
    labelKey: 'timetable.my.nav',
    path: '/timetable/my',
    group: 'academics',
    icon: 'calendar',
    roles: TIMETABLE_MY_ROLES,
    feature: 'timetable',
  },
  {
    label: 'Homework',
    labelKey: 'homework.nav',
    path: '/homework',
    group: 'academics',
    icon: 'book',
    roles: HOMEWORK_ROLES,
    feature: 'homework',
  },
  {
    label: 'Noticeboard',
    labelKey: 'app.nav.notices',
    path: '/notices',
    group: 'communication',
    icon: 'megaphone',
    roles: SCHOOL_USERS,
    unreadBadge: true,
    feature: 'notices',
  },
  {
    label: 'My alerts',
    labelKey: 'alerts.nav',
    path: '/alerts',
    group: 'communication',
    icon: 'bell',
    roles: ['parent', 'student'],
    alertBadge: true,
  },
  {
    label: 'Automation',
    labelKey: 'automation.nav',
    path: '/automation',
    group: 'communication',
    icon: 'sparkle',
    roles: AUTOMATION_VIEW_ROLES,
  },
  {
    label: 'Fees',
    labelKey: 'app.nav.fees',
    path: '/fees',
    children: [
      { path: '/fees', labelKey: 'fees.tools.nav.fees' },
      { path: '/fees/concessions', labelKey: 'fees.tools.nav.concessions', roles: FEE_VIEW_ROLES },
      { path: '/fees/late-fees', labelKey: 'fees.tools.nav.lateFees', roles: FEE_MANAGER_ROLES },
      { path: '/fees/reminders', labelKey: 'fees.tools.nav.reminders', roles: FEE_VIEW_ROLES },
      { path: '/fees/receipts', labelKey: 'fees.tools.nav.receipts', roles: FEE_PAY_ROLES },
      { path: '/fees/import', labelKey: 'fees.import.crumb', roles: FEE_MANAGER_ROLES },
    ],
    group: 'finance',
    icon: 'wallet',
    roles: FEE_USERS,
    feature: 'fees',
  },
  {
    label: 'Staff',
    labelKey: 'staff.nav',
    path: '/staff',
    children: [
      { path: '/staff/directory', labelKey: 'staff.tab.directory', roles: STAFF_DIRECTORY_ROLES },
      { path: '/staff/leave', labelKey: 'staff.tab.leave', roles: STAFF_PAGE_ROLES },
      { path: '/staff/payroll', labelKey: 'staff.tab.payroll', roles: PAYROLL_ROLES },
      { path: '/staff/payslips', labelKey: 'staff.tab.payslips', roles: PAYSLIP_ROLES },
    ],
    group: 'people',
    icon: 'idcard',
    roles: STAFF_PAGE_ROLES,
    feature: 'staff',
  },
  {
    label: 'Certificates',
    labelKey: 'certificates.nav',
    path: '/certificates',
    group: 'campus',
    icon: 'cap',
    roles: CERTIFICATE_VIEW_ROLES,
    feature: 'extras',
  },
  {
    label: 'Library',
    labelKey: 'library.nav',
    path: '/library',
    children: [
      { path: '/library/books', labelKey: 'library.tab.books', roles: LIBRARY_CATALOGUE_ROLES },
      { path: '/library/loans', labelKey: 'library.tab.loans', roles: LIBRARY_MANAGE_ROLES },
      { path: '/library/mine', labelKey: 'library.tab.mine', roles: LIBRARY_MY_LOAN_ROLES },
    ],
    group: 'campus',
    icon: 'book',
    roles: LIBRARY_CATALOGUE_ROLES,
    feature: 'extras',
  },
  {
    label: 'Schools',
    labelKey: 'app.nav.schools',
    path: '/schools',
    group: 'admin',
    icon: 'building',
    roles: ['super_admin'],
  },
  {
    label: 'Branches',
    labelKey: 'app.nav.branches',
    path: '/branches',
    group: 'admin',
    icon: 'building',
    roles: ['super_admin', 'school_owner'],
  },
  {
    label: 'Users',
    labelKey: 'app.nav.users',
    path: '/users',
    children: [
      { path: '/users', labelKey: 'app.nav.users' },
      {
        path: '/users/import',
        labelKey: 'users.import.crumb',
        roles: ['school_owner', 'management', 'headmaster'],
      },
    ],
    group: 'admin',
    icon: 'user',
    roles: USER_ADMINS,
  },
  {
    label: 'Audit log',
    labelKey: 'nav.audit',
    path: '/audit',
    group: 'admin',
    icon: 'history',
    roles: PRIVACY_ADMIN_ROLES,
  },
  {
    label: 'Data requests',
    labelKey: 'nav.dataRequests',
    path: '/data-requests',
    group: 'admin',
    icon: 'inbox',
    roles: PRIVACY_ADMIN_ROLES,
  },
  {
    label: 'School profile',
    labelKey: 'app.nav.schoolProfile',
    path: '/school',
    group: 'admin',
    icon: 'building',
    roles: ['school_owner'],
  },
  {
    label: 'School setup',
    labelKey: 'app.nav.setup',
    path: '/setup',
    group: 'admin',
    icon: 'settings',
    roles: MANAGERS,
  },
  {
    label: 'Settings',
    labelKey: 'nav.settings',
    path: '/settings',
    group: 'account',
    icon: 'gear',
  },
  ...LEGAL_ITEMS,
];

export const ROLE_LABELS: Record<Role, string> = {
  super_admin: 'Platform admin',
  school_owner: 'School owner',
  management: 'Management',
  headmaster: 'Headmaster',
  teacher: 'Teacher',
  accountant: 'Accountant',
  clerk: 'Clerk',
  parent: 'Parent',
  student: 'Student',
};

/** Translation key for each role's label (translate with `i18n.t`). `ROLE_LABELS` stays as the English fallback. */
export const ROLE_LABEL_KEYS: Record<Role, string> = {
  super_admin: 'app.role.super_admin',
  school_owner: 'app.role.school_owner',
  management: 'app.role.management',
  headmaster: 'app.role.headmaster',
  teacher: 'app.role.teacher',
  accountant: 'app.role.accountant',
  clerk: 'app.role.clerk',
  parent: 'app.role.parent',
  student: 'app.role.student',
};
