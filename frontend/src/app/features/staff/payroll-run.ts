import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { catchError, map, of, switchMap, tap } from 'rxjs';

import { apiErrorMessage } from '../../core/api/api-error';
import {
  PAYMENT_MODES,
  Payslip,
  PayrollRunDetail,
  PaymentMode,
  StaffApi,
} from '../../core/api/staff.api';
import { AuthService } from '../../core/auth/auth.service';
import { PAYROLL_FINALISE_ROLES } from '../../core/auth/permissions';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, todayIst } from '../../core/ui/dates';
import { formatPaise } from '../../core/ui/money';
import { PayslipLines } from './payslip-lines';
import { daysText, modeKey, monthLabel, runStatusBadge, runStatusKey } from './staff-labels';
import { Confirm } from '../../core/ui/confirm';

/** One payroll run in the side panel: payslips, finalise or delete while it is a draft, pay out once finalised. */
@Component({
  selector: 'sms-payroll-run',
  imports: [PayslipLines, ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './payroll-run.html',
  styleUrl: './staff-table.css',
})
export class PayrollRunPanel {
  private readonly confirm = inject(Confirm);
  private readonly api = inject(StaffApi);
  private readonly auth = inject(AuthService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  protected readonly canFinalise = this.auth.hasRole(...PAYROLL_FINALISE_ROLES);
  protected readonly modes = PAYMENT_MODES;
  protected readonly modeKey = modeKey;
  protected readonly statusKey = runStatusKey;
  protected readonly statusBadge = runStatusBadge;
  protected readonly formatPaise = formatPaise;
  protected readonly daysText = daysText;

  protected readonly run = signal<PayrollRunDetail | null>(null);
  protected readonly loading = signal(true);
  protected readonly notFound = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly notice = signal<string | null>(null);
  protected readonly busy = signal(false);
  /** Payslip whose details are open (summary, PDF and the paid form). */
  protected readonly openId = signal<number | null>(null);

  protected readonly paidForm = this.fb.group({
    paid_on: [todayIst(), Validators.required],
    payment_mode: ['bank' as PaymentMode, Validators.required],
  });

  constructor() {
    this.route.paramMap
      .pipe(
        map((p) => Number(p.get('id'))),
        tap(() => {
          this.loading.set(true);
          this.notFound.set(false);
          this.error.set(null);
          this.notice.set(null);
          this.openId.set(null);
        }),
        switchMap((id) => {
          if (!Number.isInteger(id) || id <= 0) {
            this.notFound.set(true);
            this.loading.set(false);
            return of(null);
          }
          return this.api.run(id).pipe(
            catchError((err: unknown) => {
              if (err instanceof HttpErrorResponse && err.status === 404) {
                this.notFound.set(true);
              } else {
                this.error.set(apiErrorMessage(err));
              }
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((run) => {
        this.run.set(run);
        this.loading.set(false);
      });
  }

  protected title(run: PayrollRunDetail): string {
    return monthLabel(run.year, run.month, this.i18n.lang());
  }

  protected toggle(slip: Payslip): void {
    if (this.openId() === slip.id) {
      this.openId.set(null);
      return;
    }
    this.paidForm.reset({ paid_on: todayIst(), payment_mode: 'bank' });
    this.error.set(null);
    this.openId.set(slip.id);
  }

  protected regenerate(): void {
    this.act(() => this.api.regenerateRun(this.id()), 'staff.run.regenerated');
  }

  protected async finalise(): Promise<void> {
    if (
      !(await this.confirm.ask(this.i18n.t('staff.run.confirmFinalise'), 'confirm.finalise', false))
    )
      return;
    this.act(() => this.api.finaliseRun(this.id()), 'staff.run.finalised');
  }

  protected async remove(): Promise<void> {
    if (!(await this.confirm.ask(this.i18n.t('staff.run.confirmDelete'), 'confirm.delete'))) return;
    if (this.busy()) return;
    this.busy.set(true);
    this.api.deleteRun(this.id()).subscribe({
      next: () => {
        this.busy.set(false);
        void this.router.navigate(['/staff/payroll']);
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  protected markPaid(slip: Payslip): void {
    if (this.busy()) return;
    this.error.set(null);
    if (this.paidForm.invalid) {
      this.paidForm.markAllAsTouched();
      return;
    }
    const v = this.paidForm.getRawValue();
    this.busy.set(true);
    this.api.markPaid(slip.id, { paid_on: v.paid_on, payment_mode: v.payment_mode }).subscribe({
      next: (updated) => {
        this.busy.set(false);
        this.openId.set(null);
        this.notice.set(this.i18n.t('staff.pay.marked'));
        this.run.update((r) =>
          r ? { ...r, payslips: r.payslips.map((p) => (p.id === updated.id ? updated : p)) } : r,
        );
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  protected download(slip: Payslip): void {
    this.error.set(null);
    this.api.downloadPayslip(slip).subscribe({
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });
  }

  protected paidOn(slip: Payslip): string {
    return slip.paid_on
      ? formatDate(slip.paid_on, this.i18n.lang())
      : this.i18n.t('staff.pay.notPaid');
  }

  private id(): number {
    return this.run()?.id ?? 0;
  }

  private act(call: () => ReturnType<StaffApi['regenerateRun']>, doneKey: string): void {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set(null);
    this.notice.set(null);
    call().subscribe({
      next: (run) => {
        this.busy.set(false);
        this.openId.set(null);
        this.run.set(run);
        this.notice.set(this.i18n.t(doneKey));
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }
}
