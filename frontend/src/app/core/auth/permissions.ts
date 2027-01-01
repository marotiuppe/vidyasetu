import { Role } from './auth.models';
import { AuthService } from './auth.service';

export const STUDENT_WRITER_ROLES: Role[] = [
  'super_admin',
  'school_owner',
  'management',
  'headmaster',
  'clerk',
];

/** Admissions desk: enquiries, applications, documents and conversion to a student (UX only). */
export const ADMISSION_ROLES: Role[] = ['school_owner', 'management', 'headmaster', 'clerk'];

/** Automation Center: see the switches and the delivery log (headmaster reads only; UX only). */
export const AUTOMATION_VIEW_ROLES: Role[] = ['school_owner', 'management', 'headmaster'];

/** Roles that may see the full PEN and APAAR values (UX only; the backend enforces it). */
export const IDENTIFIER_REVEAL_ROLES: Role[] = ['school_owner', 'management', 'headmaster'];

/** Admission, edit, enrolment, guardians, logins and import (UX only; the backend enforces it). */
export function canWriteStudents(auth: AuthService): boolean {
  return auth.hasRole(...STUDENT_WRITER_ROLES);
}

/** Fee managers: heads, structure, invoices, discounts, cancel, reverse. */
export const FEE_MANAGER_ROLES: Role[] = ['school_owner', 'management', 'accountant'];
/** Staff who can see invoices, payments and dues. */
export const FEE_VIEW_ROLES: Role[] = [...FEE_MANAGER_ROLES, 'clerk', 'headmaster'];
/** Roles that may record a payment. */
export const FEE_PAY_ROLES: Role[] = [...FEE_MANAGER_ROLES, 'clerk'];

/** Parent and student accounts only see their own records. */
export function isStudentSelfService(auth: AuthService): boolean {
  return auth.hasRole('parent', 'student');
}

/** Roles that may open School setup (classes and sections; academic years need school_owner). */
export const SETUP_ROLES: Role[] = ['school_owner', 'management', 'headmaster'];
/** Roles that may create a branch (the Branches screen). */
export const BRANCH_CREATOR_ROLES: Role[] = ['super_admin', 'school_owner'];

/** Year-end promotion: move students to the next year and undo a run (UX only; the backend enforces it). */
export const PROMOTION_ROLES: Role[] = ['school_owner', 'management', 'headmaster'];

/** Roles that read the audit log and handle data-rights requests. */
export const PRIVACY_ADMIN_ROLES: Role[] = [
  'super_admin',
  'school_owner',
  'management',
  'headmaster',
];

/** Exam setup: terms, subjects, class subjects, exams, grading scale, aspects and publish or lock (UX only). */
export const EXAM_CONFIG_ROLES: Role[] = ['school_owner', 'management', 'headmaster'];
/** Staff who enter marks and aspect grades: the setup roles plus teachers of the branch. */
export const EXAM_MARK_ROLES: Role[] = [...EXAM_CONFIG_ROLES, 'teacher'];
/** Staff who may read marks, aspects and class summaries (clerk is read-only). */
export const EXAM_VIEW_ROLES: Role[] = [...EXAM_MARK_ROLES, 'clerk'];
/** Report cards: staff (through a student's profile) and the family of that student. */
export const EXAM_RESULT_ROLES: Role[] = [...EXAM_VIEW_ROLES, 'parent', 'student'];

/** Timetable setup: periods, breaks and the weekly grid of each section (UX only). */
export const TIMETABLE_CONFIG_ROLES: Role[] = ['school_owner', 'management', 'headmaster'];
/** Roles that open the "My timetable" week: teachers and the family of a student. */
export const TIMETABLE_MY_ROLES: Role[] = ['teacher', 'parent', 'student'];
/** Homework: staff who read it (clerk read-only), teachers and setup roles write, families read. */
export const HOMEWORK_STAFF_ROLES: Role[] = [...TIMETABLE_CONFIG_ROLES, 'teacher', 'clerk'];
export const HOMEWORK_WRITE_ROLES: Role[] = [...TIMETABLE_CONFIG_ROLES, 'teacher'];
export const HOMEWORK_ROLES: Role[] = [...HOMEWORK_STAFF_ROLES, 'parent', 'student'];

/** Staff module pages (directory, leave, payroll, payslips): every staff role and the school owner. */
export const STAFF_PAGE_ROLES: Role[] = [
  'school_owner',
  'management',
  'headmaster',
  'teacher',
  'accountant',
  'clerk',
];
/** Staff directory: read-only for the setup roles and clerks. */
export const STAFF_DIRECTORY_ROLES: Role[] = [
  'school_owner',
  'management',
  'headmaster',
  'clerk',
  'accountant',
];
/** Edit a staff member's profile (UX only; the backend enforces it). */
export const STAFF_PROFILE_WRITE_ROLES: Role[] = ['school_owner', 'management'];
/** Staff who have their own leave balance and can apply (the school owner is not staff). */
export const STAFF_MEMBER_ROLES: Role[] = [
  'management',
  'headmaster',
  'teacher',
  'accountant',
  'clerk',
];
/** Approve or reject leave, and see the approvals list. */
export const LEAVE_APPROVER_ROLES: Role[] = ['school_owner', 'management', 'headmaster'];
/** Create and edit leave types. */
export const LEAVE_TYPE_WRITE_ROLES: Role[] = ['school_owner'];
/** Salary lines and payroll runs. */
export const PAYROLL_ROLES: Role[] = ['school_owner', 'management', 'accountant'];
/** Finalise a payroll run (finalised runs are never reopened). */
export const PAYROLL_FINALISE_ROLES: Role[] = ['school_owner', 'management'];
/** Own payslips (the school owner is not staff). */
export const PAYSLIP_ROLES: Role[] = ['management', 'headmaster', 'teacher', 'accountant', 'clerk'];

/** Certificates: list, view, PDF and prefill. Clerks may issue bonafide certificates only (UX only; the backend enforces it). */
export const CERTIFICATE_VIEW_ROLES: Role[] = ['school_owner', 'management', 'headmaster', 'clerk'];
/** Transfer and leaving certificates, and cancelling any certificate (UX only; the backend enforces it). */
export const CERTIFICATE_MANAGER_ROLES: Role[] = ['school_owner', 'management', 'headmaster'];

/** Library: books, copies, issue, return, lost copies and fines (UX only; the backend enforces it). */
export const LIBRARY_MANAGE_ROLES: Role[] = ['school_owner', 'management', 'headmaster', 'clerk'];
/** Library catalogue with availability: the managers, teachers, accountants and the family of a student. */
export const LIBRARY_CATALOGUE_ROLES: Role[] = [
  ...LIBRARY_MANAGE_ROLES,
  'teacher',
  'accountant',
  'student',
  'parent',
];
/** Own library loans: staff members (the school owner is not staff), students and parents. */
export const LIBRARY_MY_LOAN_ROLES: Role[] = [...STAFF_MEMBER_ROLES, 'parent', 'student'];

/** Whose dashboards a role may open (read-only). Mirrors the backend's rule. */
export const DASHBOARD_VIEWS: Partial<Record<Role, Role[]>> = {
  school_owner: ['management', 'headmaster', 'teacher', 'accountant', 'clerk', 'parent', 'student'],
  management: ['headmaster', 'teacher', 'accountant', 'clerk', 'parent', 'student'],
  headmaster: ['teacher', 'accountant', 'clerk', 'parent', 'student'],
};
