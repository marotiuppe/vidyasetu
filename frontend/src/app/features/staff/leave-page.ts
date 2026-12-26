import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';

import {
  LEAVE_STATUSES,
  LeaveBalance,
  LeaveRequest,
  LeaveStatus,
  StaffApi,
} from '../../core/api/staff.api';
import { apiErrorMessage } from '../../core/api/api-error';
import { AuthService } from '../../core/auth/auth.service';
import {
  LEAVE_APPROVER_ROLES,
  LEAVE_TYPE_WRITE_ROLES,
  STAFF_MEMBER_ROLES,
} from '../../core/auth/permissions';
import { I18n } from '../../core/i18n/i18n';
import { Drawer } from '../../core/ui/drawer';
import { formatDate } from '../../core/ui/dates';
import { Icon } from '../../core/ui/icon';
import { LeaveApply } from './leave-apply';
import { LeaveDetail } from './leave-detail';
import { LeaveTypes } from './leave-types';
import { daysText, leaveStatusBadge, leaveStatusKey } from './staff-labels';

const PAGE_SIZE = 25;

/** Leave tab: own balances and requests for staff, approvals for approvers, and leave types. */
@Component({
  selector: 'sms-leave-page',
  imports: [Drawer, Icon, LeaveApply, LeaveDetail, LeaveTypes],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './leave-page.html',
  styleUrl: './staff-table.css',
})
export class LeavePage {
  private readonly api = inject(StaffApi);
  private readonly auth = inject(AuthService);
  protected readonly i18n = inject(I18n);

  protected readonly isStaff = this.auth.hasRole(...STAFF_MEMBER_ROLES);
  protected readonly isApprover = this.auth.hasRole(...LEAVE_APPROVER_ROLES);
  protected readonly pageSize = PAGE_SIZE;
  protected readonly statuses = LEAVE_STATUSES;
  protected readonly statusKey = leaveStatusKey;
  protected readonly statusBadge = leaveStatusBadge;
  protected readonly formatDate = formatDate;
  protected readonly daysText = daysText;
  protected readonly isOwner = this.auth.hasRole(...LEAVE_TYPE_WRITE_ROLES);

  protected readonly balances = signal<LeaveBalance[]>([]);
  protected readonly balancesError = signal<string | null>(null);

  protected readonly mine = signal<LeaveRequest[]>([]);
  protected readonly minePage = signal(1);
  protected readonly mineTotal = signal(0);
  protected readonly mineLoading = signal(true);
  protected readonly mineError = signal<string | null>(null);

  protected readonly approvals = signal<LeaveRequest[]>([]);
  protected readonly approvalsStatus = signal<LeaveStatus | ''>('pending');
  protected readonly approvalsPage = signal(1);
  protected readonly approvalsTotal = signal(0);
  protected readonly approvalsLoading = signal(true);
  protected readonly approvalsError = signal<string | null>(null);

  /** Form drawer for a new request, and the request whose panel is open. */
  protected readonly applying = signal(false);
  protected readonly selected = signal<LeaveRequest | null>(null);

  private mineVersion = 0;
  private approvalsVersion = 0;

  constructor() {
    if (this.isStaff) this.loadBalances();
    if (this.isStaff) this.loadMine();
    if (this.isApprover) this.loadApprovals();
  }

  protected loadBalances(): void {
    this.api.balances().subscribe({
      next: (rows) => this.balances.set(rows),
      error: (err: unknown) => this.balancesError.set(apiErrorMessage(err)),
    });
  }

  protected loadMine(): void {
    const version = ++this.mineVersion;
    this.mineLoading.set(true);
    this.mineError.set(null);
    this.api.leave('mine', '', this.minePage(), PAGE_SIZE).subscribe({
      next: (res) => {
        if (version !== this.mineVersion) return;
        this.mine.set(res.items);
        this.mineTotal.set(res.total);
        this.mineLoading.set(false);
      },
      error: (err: unknown) => {
        if (version !== this.mineVersion) return;
        this.mineError.set(apiErrorMessage(err));
        this.mineLoading.set(false);
      },
    });
  }

  protected loadApprovals(): void {
    const version = ++this.approvalsVersion;
    this.approvalsLoading.set(true);
    this.approvalsError.set(null);
    this.api.leave('approvals', this.approvalsStatus(), this.approvalsPage(), PAGE_SIZE).subscribe({
      next: (res) => {
        if (version !== this.approvalsVersion) return;
        this.approvals.set(res.items);
        this.approvalsTotal.set(res.total);
        this.approvalsLoading.set(false);
      },
      error: (err: unknown) => {
        if (version !== this.approvalsVersion) return;
        this.approvalsError.set(apiErrorMessage(err));
        this.approvalsLoading.set(false);
      },
    });
  }

  protected onApprovalsStatus(e: Event): void {
    this.approvalsStatus.set((e.target as HTMLSelectElement).value as LeaveStatus | '');
    this.approvalsPage.set(1);
    this.loadApprovals();
  }

  /** A request was applied, decided or cancelled: refresh everything the page shows. */
  protected changed(): void {
    this.applying.set(false);
    this.selected.set(null);
    if (this.isStaff) this.loadBalances();
    if (this.isStaff) this.loadMine();
    if (this.isApprover) this.loadApprovals();
  }

  protected page(scope: 'mine' | 'approvals', delta: number): void {
    if (scope === 'mine') {
      if (delta < 0 && this.minePage() <= 1) return;
      if (delta > 0 && this.minePage() * PAGE_SIZE >= this.mineTotal()) return;
      this.minePage.update((p) => p + delta);
      this.loadMine();
    } else {
      if (delta < 0 && this.approvalsPage() <= 1) return;
      if (delta > 0 && this.approvalsPage() * PAGE_SIZE >= this.approvalsTotal()) return;
      this.approvalsPage.update((p) => p + delta);
      this.loadApprovals();
    }
  }

  protected rangeText(page: number, total: number, count: number): string {
    if (!total) return '';
    const from = (page - 1) * PAGE_SIZE + 1;
    return this.i18n.t('staff.range', { from, to: from + count - 1, total });
  }

  /** Dates on a list row: one date for a single day, otherwise a range. */
  protected dates(r: LeaveRequest): string {
    const from = formatDate(r.from_date, this.i18n.lang());
    if (r.from_date === r.to_date) return from;
    return `${from} – ${formatDate(r.to_date, this.i18n.lang())}`;
  }
}
