import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink, RouterOutlet } from '@angular/router';

import { AcademicsApi, Branch } from '../../core/api/academics.api';
import { apiErrorMessage, placeServerErrors } from '../../core/api/api-error';
import { PayrollRun, StaffApi } from '../../core/api/staff.api';
import { AuthService } from '../../core/auth/auth.service';
import { I18n } from '../../core/i18n/i18n';
import { Drawer } from '../../core/ui/drawer';
import { formatPaise } from '../../core/ui/money';
import { todayIst } from '../../core/ui/dates';
import { Icon } from '../../core/ui/icon';
import { fieldError, monthLabel, monthName, runStatusBadge, runStatusKey } from './staff-labels';

/** Payroll tab: monthly runs per branch. Open a run to review, finalise, delete or mark payslips paid. */
@Component({
  selector: 'sms-payroll-page',
  imports: [Drawer, Icon, ReactiveFormsModule, RouterLink, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './payroll-page.html',
  styleUrl: './staff-table.css',
})
export class PayrollPage {
  private readonly api = inject(StaffApi);
  private readonly academics = inject(AcademicsApi);
  private readonly auth = inject(AuthService);
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly router = inject(Router);
  private readonly here = inject(ActivatedRoute);
  protected readonly i18n = inject(I18n);

  /** A school owner runs payroll for any branch and must pick one; branch accountants and managers use their own. */
  protected readonly canPickBranch = this.auth.user()?.branch_id == null;
  protected readonly months = Array.from({ length: 12 }, (_, i) => i + 1);
  protected readonly monthName = monthName;
  protected readonly monthLabel = monthLabel;
  protected readonly statusKey = runStatusKey;
  protected readonly statusBadge = runStatusBadge;
  protected readonly formatPaise = formatPaise;
  protected readonly fieldError = (c: Parameters<typeof fieldError>[0]) =>
    fieldError(c, this.i18n.t);

  protected readonly runs = signal<PayrollRun[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly branches = signal<Branch[]>([]);
  protected readonly creating = signal(false);
  protected readonly detailOpen = signal(false);
  protected readonly busy = signal(false);
  protected readonly formError = signal<string | null>(null);

  protected readonly form = this.fb.group({
    year: [
      Number(todayIst().slice(0, 4)),
      [Validators.required, Validators.min(2000), Validators.max(2100)],
    ],
    month: [Number(todayIst().slice(5, 7)), Validators.required],
    branch_id: [0],
  });

  constructor() {
    if (this.canPickBranch) {
      this.academics.activeBranches().subscribe({
        next: (b) => this.branches.set(b.filter((x) => x.is_active)),
        error: () => undefined,
      });
    }
    this.loadRuns();
  }

  protected loadRuns(): void {
    this.loading.set(true);
    this.error.set(null);
    this.api.runs().subscribe({
      next: (rows) => {
        this.runs.set(rows);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.error.set(apiErrorMessage(err));
        this.loading.set(false);
      },
    });
  }

  protected openNew(): void {
    this.form.reset({
      year: Number(todayIst().slice(0, 4)),
      month: Number(todayIst().slice(5, 7)),
      branch_id: 0,
    });
    this.formError.set(null);
    this.creating.set(true);
  }

  protected closeNew(): void {
    this.creating.set(false);
  }

  protected saveNew(): void {
    if (this.busy()) return;
    this.formError.set(null);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const v = this.form.getRawValue();
    if (this.canPickBranch && v.branch_id === 0) {
      this.formError.set(this.i18n.t('staff.pay.branchRequired'));
      return;
    }
    this.busy.set(true);
    this.api
      .createRun({
        year: v.year,
        month: v.month,
        ...(this.canPickBranch ? { branch_id: v.branch_id } : {}),
      })
      .subscribe({
        next: (run) => {
          this.busy.set(false);
          this.creating.set(false);
          this.loadRuns();
          void this.router.navigate(['/staff/payroll', run.id]);
        },
        error: (err: unknown) => {
          this.busy.set(false);
          const message = placeServerErrors(this.form, err);
          this.formError.set(message ?? apiErrorMessage(err));
        },
      });
  }

  protected closeDetail(): void {
    void this.router.navigate(['./'], { relativeTo: this.here });
  }

  /** The run may have changed (or been deleted) while its panel was open. */
  protected detailClosed(): void {
    this.detailOpen.set(false);
    this.loadRuns();
  }
}
