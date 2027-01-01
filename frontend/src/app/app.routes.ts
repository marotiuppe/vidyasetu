import { inject } from '@angular/core';
import { Routes } from '@angular/router';

import {
  authGuard,
  mfaSetupGuard,
  mustChangePasswordGuard,
  policyGuard,
  publicOnlyMatch,
  roleGuard,
} from './core/auth/auth.guard';
import {
  ADMISSION_ROLES,
  AUTOMATION_VIEW_ROLES,
  CERTIFICATE_VIEW_ROLES,
  EXAM_RESULT_ROLES,
  EXAM_VIEW_ROLES,
  FEE_MANAGER_ROLES,
  FEE_PAY_ROLES,
  FEE_VIEW_ROLES,
  HOMEWORK_ROLES,
  LIBRARY_CATALOGUE_ROLES,
  LIBRARY_MANAGE_ROLES,
  LIBRARY_MY_LOAN_ROLES,
  PAYROLL_ROLES,
  PAYSLIP_ROLES,
  PRIVACY_ADMIN_ROLES,
  PROMOTION_ROLES,
  STAFF_DIRECTORY_ROLES,
  STAFF_PAGE_ROLES,
  STUDENT_WRITER_ROLES,
  TIMETABLE_CONFIG_ROLES,
  TIMETABLE_MY_ROLES,
} from './core/auth/permissions';
import { AuthService } from './core/auth/auth.service';
import { moduleGuard } from './core/api/module.guard';

const LEGAL_CHILDREN: Routes = [
  {
    path: 'privacy',
    data: { title: 'Privacy policy' },
    loadComponent: () => import('./features/legal/privacy-policy').then((m) => m.PrivacyPolicy),
  },
  {
    path: 'terms',
    data: { title: 'Terms of use' },
    loadComponent: () => import('./features/legal/terms-of-use').then((m) => m.TermsOfUse),
  },
  {
    path: 'children',
    data: { title: "Children's privacy" },
    loadComponent: () => import('./features/legal/children-privacy').then((m) => m.ChildrenPrivacy),
  },
  {
    path: 'cookies',
    data: { title: 'Cookies and storage' },
    loadComponent: () => import('./features/legal/cookies-notice').then((m) => m.CookiesNotice),
  },
  {
    path: 'accessibility',
    data: { title: 'Accessibility statement' },
    loadComponent: () =>
      import('./features/legal/accessibility-statement').then((m) => m.AccessibilityStatement),
  },
  {
    path: 'grievance',
    data: { title: 'Grievances' },
    loadComponent: () => import('./features/legal/grievances').then((m) => m.Grievances),
  },
  {
    path: 'security',
    data: { title: 'Security and disclosure' },
    loadComponent: () =>
      import('./features/legal/security-disclosure').then((m) => m.SecurityDisclosure),
  },
];

export const routes: Routes = [
  {
    path: 'login',
    loadComponent: () => import('./features/login/login').then((m) => m.Login),
  },
  {
    // Forced (or voluntary) password change. Outside the shell so nothing else is reachable from it.
    path: 'change-password',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/password/change-password').then((m) => m.ChangePassword),
  },
  {
    // Blocking acceptance of the current Privacy Policy and Terms of Use (outside the shell).
    path: 'accept-policies',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/policies/accept-policies').then((m) => m.AcceptPolicies),
  },
  {
    // Online application form for one school (public, no sign-in, outside the shell).
    path: 'apply/:code',
    data: { title: 'Apply for admission' },
    loadComponent: () => import('./features/admissions/apply-page').then((m) => m.ApplyPage),
  },
  {
    // The same pages for one school, reached by its school code (public, no sign-in needed).
    path: 's/:code',
    loadComponent: () => import('./features/legal/legal-layout').then((m) => m.LegalLayout),
    children: LEGAL_CHILDREN,
  },
  {
    // Public landing page for visitors; signed-in users fall through to the shell (dashboard).
    path: '',
    pathMatch: 'full',
    canMatch: [publicOnlyMatch],
    loadComponent: () => import('./features/landing/landing').then((m) => m.Landing),
  },
  {
    // Every signed-in screen renders inside the shell (sidebar + top bar).
    // Give each child route `data: { title }` for the breadcrumb.
    path: '',
    canActivate: [authGuard],
    // Checked on every child navigation: a user who must change the password stays on that screen.
    canActivateChild: [mustChangePasswordGuard, mfaSetupGuard, policyGuard],
    loadComponent: () => import('./core/layout/shell').then((m) => m.Shell),
    children: [
      {
        path: '',
        pathMatch: 'full',
        data: { title: 'Overview', titleKey: 'app.nav.overview' },
        loadComponent: () => import('./features/dashboard/dashboard').then((m) => m.Dashboard),
      },
      {
        // Read-only dashboard of someone lower in the school.
        path: 'overview/:role',
        data: { title: 'Role dashboard', titleKey: 'app.view.title' },
        canActivate: [roleGuard('school_owner', 'management', 'headmaster')],
        loadComponent: () => import('./features/dashboard/dashboard').then((m) => m.Dashboard),
      },
      {
        // The legal pages again, inside the app, for the menu.
        path: 'legal',
        loadComponent: () => import('./features/legal/legal-in-app').then((m) => m.LegalInApp),
        children: LEGAL_CHILDREN,
      },
      {
        path: 'students',
        data: { title: 'Student records', titleKey: 'app.nav.students' },
        canActivate: [moduleGuard('students')],
        loadComponent: () => import('./features/students/student-list').then((m) => m.StudentList),
        children: [
          {
            path: 'new',
            data: { title: 'New admission', titleKey: 'app.crumb.newAdmission' },
            canActivate: [moduleGuard('students'), roleGuard(...STUDENT_WRITER_ROLES)],
            loadComponent: () =>
              import('./features/students/student-form').then((m) => m.StudentForm),
          },
          {
            path: ':id',
            data: { title: 'Student profile', titleKey: 'app.crumb.studentProfile' },
            loadComponent: () =>
              import('./features/students/student-profile').then((m) => m.StudentProfile),
          },
        ],
      },
      {
        path: 'admissions/leads',
        data: { title: 'Enquiry calls', titleKey: 'assistant.leads.nav' },
        canActivate: [roleGuard(...ADMISSION_ROLES), moduleGuard('admissions')],
        loadComponent: () => import('./features/admissions/lead-list').then((m) => m.LeadList),
      },
      {
        path: 'admissions/faqs',
        data: { title: 'Chat answers', titleKey: 'assistant.faqs.nav' },
        canActivate: [roleGuard(...ADMISSION_ROLES), moduleGuard('admissions')],
        loadComponent: () => import('./features/admissions/faq-list').then((m) => m.FaqList),
      },
      {
        path: 'admissions',
        data: { title: 'Admissions', titleKey: 'admissions.nav' },
        canActivate: [roleGuard(...ADMISSION_ROLES), moduleGuard('admissions')],
        loadComponent: () =>
          import('./features/admissions/admission-list').then((m) => m.AdmissionList),
        children: [
          {
            path: 'new',
            data: { title: 'New enquiry', titleKey: 'admissions.crumb.new' },
            canActivate: [roleGuard(...ADMISSION_ROLES), moduleGuard('admissions')],
            loadComponent: () =>
              import('./features/admissions/admission-new').then((m) => m.AdmissionNew),
          },
          {
            path: ':id',
            data: { title: 'Application', titleKey: 'admissions.crumb.detail' },
            loadComponent: () =>
              import('./features/admissions/admission-detail').then((m) => m.AdmissionDetailPage),
          },
        ],
      },
      {
        path: 'promotion',
        data: { title: 'Year-end promotion', titleKey: 'promotion.nav' },
        canActivate: [roleGuard(...PROMOTION_ROLES), moduleGuard('students')],
        loadComponent: () => import('./features/promotion/promotion').then((m) => m.Promotion),
      },
      {
        path: 'attendance',
        data: { title: 'Attendance', titleKey: 'app.nav.attendance' },
        canActivate: [
          roleGuard(
            'school_owner',
            'management',
            'headmaster',
            'teacher',
            'accountant',
            'clerk',
            'parent',
            'student',
          ),
          moduleGuard('attendance'),
        ],
        loadComponent: () => import('./features/attendance/attendance').then((m) => m.Attendance),
      },
      {
        // Parent and student inbox of in-app alerts.
        path: 'alerts',
        data: { title: 'My alerts', titleKey: 'alerts.nav' },
        canActivate: [roleGuard('parent', 'student')],
        loadComponent: () => import('./features/alerts/alerts-page').then((m) => m.AlertsPage),
      },
      {
        // Automation Center: the school's automatic alert switches and delivery log.
        path: 'automation',
        data: { title: 'Automation', titleKey: 'automation.nav' },
        canActivate: [roleGuard(...AUTOMATION_VIEW_ROLES)],
        loadComponent: () =>
          import('./features/automation/automation-page').then((m) => m.AutomationPage),
      },
      {
        path: 'notices',
        data: { title: 'Noticeboard', titleKey: 'app.nav.notices' },
        canActivate: [
          roleGuard(
            'school_owner',
            'management',
            'headmaster',
            'teacher',
            'accountant',
            'clerk',
            'parent',
            'student',
          ),
          moduleGuard('notices'),
        ],
        loadComponent: () => import('./features/notices/notices').then((m) => m.Notices),
      },
      {
        path: 'fees',
        data: { title: 'Fees', titleKey: 'app.nav.fees' },
        canActivate: [
          roleGuard(
            'school_owner',
            'management',
            'accountant',
            'clerk',
            'headmaster',
            'parent',
            'student',
          ),
          moduleGuard('fees'),
        ],
        loadComponent: () => import('./features/fees/fees').then((m) => m.Fees),
      },
      {
        path: 'fees/concessions',
        data: { title: 'Concessions', titleKey: 'fees.tools.nav.concessions' },
        canActivate: [roleGuard(...FEE_VIEW_ROLES), moduleGuard('fees')],
        loadComponent: () =>
          import('./features/fees/concessions-page').then((m) => m.ConcessionsPage),
      },
      {
        path: 'fees/late-fees',
        data: { title: 'Late fees', titleKey: 'fees.tools.nav.lateFees' },
        canActivate: [roleGuard(...FEE_MANAGER_ROLES), moduleGuard('fees')],
        loadComponent: () => import('./features/fees/late-fees-page').then((m) => m.LateFeesPage),
      },
      {
        path: 'fees/reminders',
        data: { title: 'Fee reminders', titleKey: 'fees.tools.nav.reminders' },
        canActivate: [roleGuard(...FEE_VIEW_ROLES), moduleGuard('fees')],
        loadComponent: () => import('./features/fees/reminders-page').then((m) => m.RemindersPage),
      },
      {
        path: 'fees/receipts',
        data: { title: 'Receipt checks', titleKey: 'fees.tools.nav.receipts' },
        canActivate: [roleGuard(...FEE_PAY_ROLES), moduleGuard('fees')],
        loadComponent: () => import('./features/fees/receipts-page').then((m) => m.ReceiptsPage),
      },
      {
        path: 'fees/import',
        data: { title: 'Import fee structure', titleKey: 'fees.import.crumb' },
        canActivate: [roleGuard(...FEE_MANAGER_ROLES), moduleGuard('fees')],
        loadComponent: () => import('./features/fees/fee-import').then((m) => m.FeeImport),
      },
      {
        path: 'exams',
        data: { title: 'Exams', titleKey: 'exams.nav' },
        canActivate: [roleGuard(...EXAM_VIEW_ROLES), moduleGuard('exams')],
        loadComponent: () => import('./features/exams/exams').then((m) => m.ExamsPage),
      },
      {
        path: 'exams/marks',
        data: { title: 'Marks entry', titleKey: 'exams.crumb.marks' },
        canActivate: [roleGuard(...EXAM_VIEW_ROLES), moduleGuard('exams')],
        loadComponent: () => import('./features/exams/marks-entry').then((m) => m.MarksEntry),
      },
      {
        path: 'exams/aspects',
        data: { title: 'Aspect grades', titleKey: 'exams.crumb.aspects' },
        canActivate: [roleGuard(...EXAM_VIEW_ROLES), moduleGuard('exams')],
        loadComponent: () =>
          import('./features/exams/aspect-grades').then((m) => m.AspectGradesPage),
      },
      {
        path: 'exams/class-summary',
        data: { title: 'Class summary', titleKey: 'exams.crumb.summary' },
        canActivate: [roleGuard(...EXAM_VIEW_ROLES), moduleGuard('exams')],
        loadComponent: () =>
          import('./features/exams/class-summary').then((m) => m.ClassSummaryPage),
      },
      {
        path: 'results',
        data: { title: 'Results', titleKey: 'exams.results.nav' },
        canActivate: [roleGuard(...EXAM_RESULT_ROLES), moduleGuard('exams')],
        loadComponent: () =>
          import('./features/exams/results/results-page').then((m) => m.ResultsPage),
      },
      {
        path: 'timetable',
        data: { title: 'Timetable', titleKey: 'timetable.nav' },
        canActivate: [roleGuard(...TIMETABLE_CONFIG_ROLES), moduleGuard('timetable')],
        loadComponent: () => import('./features/timetable/timetable').then((m) => m.TimetablePage),
      },
      {
        path: 'timetable/my',
        data: { title: 'My timetable', titleKey: 'timetable.my.nav' },
        canActivate: [roleGuard(...TIMETABLE_MY_ROLES), moduleGuard('timetable')],
        loadComponent: () => import('./features/timetable/my-timetable').then((m) => m.MyTimetable),
      },
      {
        path: 'homework',
        data: { title: 'Homework', titleKey: 'homework.nav' },
        canActivate: [roleGuard(...HOMEWORK_ROLES), moduleGuard('homework')],
        loadComponent: () => import('./features/homework/homework').then((m) => m.HomeworkPage),
      },
      {
        path: 'staff',
        data: { title: 'Staff', titleKey: 'staff.nav' },
        canActivate: [roleGuard(...STAFF_PAGE_ROLES), moduleGuard('staff')],
        loadComponent: () => import('./features/staff/staff').then((m) => m.StaffPage),
        children: [
          {
            // Land on the first tab this role may open.
            path: '',
            pathMatch: 'full',
            redirectTo: () => {
              const auth = inject(AuthService);
              if (auth.hasRole(...STAFF_DIRECTORY_ROLES)) return '/staff/directory';
              if (auth.hasRole(...PAYROLL_ROLES)) return '/staff/payroll';
              return '/staff/leave';
            },
          },
          {
            path: 'directory',
            data: { title: 'Directory', titleKey: 'staff.tab.directory' },
            canActivate: [roleGuard(...STAFF_DIRECTORY_ROLES)],
            loadComponent: () =>
              import('./features/staff/staff-directory').then((m) => m.StaffDirectory),
            children: [
              {
                path: ':userId',
                data: { title: 'Staff profile', titleKey: 'staff.crumb.profile' },
                loadComponent: () =>
                  import('./features/staff/staff-detail').then((m) => m.StaffDetail),
              },
            ],
          },
          {
            path: 'leave',
            data: { title: 'Leave', titleKey: 'staff.tab.leave' },
            loadComponent: () => import('./features/staff/leave-page').then((m) => m.LeavePage),
          },
          {
            path: 'payroll',
            data: { title: 'Payroll', titleKey: 'staff.tab.payroll' },
            canActivate: [roleGuard(...PAYROLL_ROLES)],
            loadComponent: () => import('./features/staff/payroll-page').then((m) => m.PayrollPage),
            children: [
              {
                path: ':id',
                data: { title: 'Payroll run', titleKey: 'staff.crumb.run' },
                loadComponent: () =>
                  import('./features/staff/payroll-run').then((m) => m.PayrollRunPanel),
              },
            ],
          },
          {
            path: 'payslips',
            data: { title: 'My payslips', titleKey: 'staff.tab.payslips' },
            canActivate: [roleGuard(...PAYSLIP_ROLES)],
            loadComponent: () => import('./features/staff/my-payslips').then((m) => m.MyPayslips),
          },
        ],
      },
      {
        path: 'certificates',
        data: { title: 'Certificates', titleKey: 'certificates.nav' },
        canActivate: [roleGuard(...CERTIFICATE_VIEW_ROLES), moduleGuard('extras')],
        loadComponent: () =>
          import('./features/certificates/certificates').then((m) => m.CertificatesPage),
        children: [
          {
            path: 'new',
            data: { title: 'Issue certificate', titleKey: 'certificates.crumb.new' },
            canActivate: [roleGuard(...CERTIFICATE_VIEW_ROLES), moduleGuard('extras')],
            loadComponent: () =>
              import('./features/certificates/certificate-issue').then((m) => m.CertificateIssue),
          },
          {
            path: ':id',
            data: { title: 'Certificate', titleKey: 'certificates.crumb.detail' },
            loadComponent: () =>
              import('./features/certificates/certificate-detail').then((m) => m.CertificateDetail),
          },
        ],
      },
      {
        // Library: the books tab is open to every role that reads the catalogue; loans are for managers;
        // "My loans" is for staff, students and parents. Each tab is a child route.
        path: 'library',
        data: { title: 'Library', titleKey: 'library.nav' },
        canActivate: [roleGuard(...LIBRARY_CATALOGUE_ROLES), moduleGuard('extras')],
        loadComponent: () => import('./features/library/library').then((m) => m.LibraryPage),
        children: [
          {
            path: '',
            pathMatch: 'full',
            redirectTo: 'books',
          },
          {
            path: 'books',
            data: { title: 'Books', titleKey: 'library.tab.books' },
            canActivate: [roleGuard(...LIBRARY_CATALOGUE_ROLES), moduleGuard('extras')],
            loadComponent: () => import('./features/library/books-page').then((m) => m.BooksPage),
            children: [
              {
                path: 'new',
                data: { title: 'Add book', titleKey: 'library.crumb.new' },
                canActivate: [roleGuard(...LIBRARY_MANAGE_ROLES)],
                loadComponent: () => import('./features/library/book-form').then((m) => m.BookForm),
              },
              {
                path: ':id',
                data: { title: 'Book', titleKey: 'library.crumb.detail' },
                loadComponent: () =>
                  import('./features/library/book-detail').then((m) => m.BookDetailPage),
              },
            ],
          },
          {
            path: 'loans',
            data: { title: 'Loans', titleKey: 'library.tab.loans' },
            canActivate: [roleGuard(...LIBRARY_MANAGE_ROLES), moduleGuard('extras')],
            loadComponent: () => import('./features/library/loans-page').then((m) => m.LoansPage),
          },
          {
            path: 'mine',
            data: { title: 'My loans', titleKey: 'library.tab.mine' },
            canActivate: [roleGuard(...LIBRARY_MY_LOAN_ROLES), moduleGuard('extras')],
            loadComponent: () => import('./features/library/my-loans').then((m) => m.MyLoansPage),
          },
        ],
      },
      {
        path: 'setup',
        data: { title: 'School setup', titleKey: 'app.nav.setup' },
        canActivate: [roleGuard('school_owner', 'management', 'headmaster')],
        loadComponent: () => import('./features/setup/setup').then((m) => m.Setup),
      },
      {
        path: 'school',
        data: { title: 'School profile', titleKey: 'app.nav.schoolProfile' },
        canActivate: [roleGuard('school_owner')],
        loadComponent: () =>
          import('./features/school-profile/school-profile').then((m) => m.SchoolProfile),
      },
      {
        path: 'schools',
        data: { title: 'Schools', titleKey: 'app.nav.schools' },
        canActivate: [roleGuard('super_admin')],
        loadComponent: () => import('./features/schools/schools').then((m) => m.Schools),
      },
      {
        path: 'branches',
        data: { title: 'Branches', titleKey: 'app.nav.branches' },
        canActivate: [roleGuard('super_admin', 'school_owner')],
        loadComponent: () => import('./features/branches/branches').then((m) => m.Branches),
      },
      {
        path: 'users',
        data: { title: 'Users', titleKey: 'app.nav.users' },
        canActivate: [roleGuard('super_admin', 'school_owner', 'management', 'headmaster')],
        loadComponent: () => import('./features/users/users').then((m) => m.Users),
      },
      {
        path: 'users/import',
        data: { title: 'Import users', titleKey: 'users.import.crumb' },
        canActivate: [roleGuard('school_owner', 'management', 'headmaster')],
        loadComponent: () => import('./features/users/users-import').then((m) => m.UsersImport),
      },
      {
        path: 'settings',
        data: { title: 'Settings', titleKey: 'nav.settings' },
        loadComponent: () => import('./features/settings/settings').then((m) => m.Settings),
      },
      {
        path: 'settings/privacy',
        data: { title: 'Privacy and data', titleKey: 'app.crumb.privacyData' },
        loadComponent: () => import('./features/privacy/privacy').then((m) => m.Privacy),
      },
      {
        path: 'account/mfa',
        data: { title: 'Two-factor sign-in', titleKey: 'app.crumb.twoFactor' },
        loadComponent: () => import('./features/mfa/mfa-setup').then((m) => m.MfaSetup),
      },
      {
        path: 'audit',
        data: { title: 'Audit log', titleKey: 'nav.audit' },
        canActivate: [roleGuard(...PRIVACY_ADMIN_ROLES)],
        loadComponent: () => import('./features/audit/audit').then((m) => m.Audit),
      },
      {
        path: 'data-requests',
        data: { title: 'Data requests', titleKey: 'nav.dataRequests' },
        canActivate: [roleGuard(...PRIVACY_ADMIN_ROLES)],
        loadComponent: () =>
          import('./features/data-requests/data-requests').then((m) => m.DataRequests),
      },
      {
        path: 'account',
        data: { title: 'Account', titleKey: 'app.crumb.account' },
        loadComponent: () => import('./features/account/account').then((m) => m.Account),
      },
    ],
  },
  {
    // Public legal pages: outside the shell and without authGuard, so visitors and signed-in users can read them.
    path: '',
    loadComponent: () => import('./features/legal/legal-layout').then((m) => m.LegalLayout),
    children: LEGAL_CHILDREN,
  },
  { path: '**', redirectTo: '' },
];
