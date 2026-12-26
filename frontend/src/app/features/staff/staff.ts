import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

import { Role } from '../../core/auth/auth.models';
import { AuthService } from '../../core/auth/auth.service';
import {
  PAYROLL_ROLES,
  PAYSLIP_ROLES,
  STAFF_DIRECTORY_ROLES,
  STAFF_PAGE_ROLES,
} from '../../core/auth/permissions';
import { I18n } from '../../core/i18n/i18n';

interface StaffTab {
  path: string;
  label: string;
  roles: Role[];
}

const TABS: StaffTab[] = [
  { path: '/staff/directory', label: 'staff.tab.directory', roles: STAFF_DIRECTORY_ROLES },
  { path: '/staff/leave', label: 'staff.tab.leave', roles: STAFF_PAGE_ROLES },
  { path: '/staff/payroll', label: 'staff.tab.payroll', roles: PAYROLL_ROLES },
  { path: '/staff/payslips', label: 'staff.tab.payslips', roles: PAYSLIP_ROLES },
];

/** Staff module shell: the tabs a role may open, and the active tab's screen. */
@Component({
  selector: 'sms-staff-page',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './staff.html',
  styleUrl: './staff.css',
})
export class StaffPage {
  private readonly auth = inject(AuthService);
  protected readonly i18n = inject(I18n);

  protected readonly tabs = computed(() => TABS.filter((t) => this.auth.hasRole(...t.roles)));
}
