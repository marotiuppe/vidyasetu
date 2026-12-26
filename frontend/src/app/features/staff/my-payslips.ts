import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';

import { apiErrorMessage } from '../../core/api/api-error';
import { Payslip, StaffApi } from '../../core/api/staff.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { Drawer } from '../../core/ui/drawer';
import { formatPaise } from '../../core/ui/money';
import { PayslipLines } from './payslip-lines';
import { monthLabel } from './staff-labels';

/** The signed-in staff member's own finalised payslips. */
@Component({
  selector: 'sms-my-payslips',
  imports: [Drawer, PayslipLines],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './my-payslips.html',
  styleUrl: './staff-table.css',
})
export class MyPayslips {
  private readonly api = inject(StaffApi);
  protected readonly i18n = inject(I18n);

  protected readonly monthLabel = monthLabel;
  protected readonly formatPaise = formatPaise;

  protected readonly slips = signal<Payslip[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly selected = signal<Payslip | null>(null);

  constructor() {
    this.api.myPayslips().subscribe({
      next: (rows) => {
        this.slips.set(rows);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.error.set(apiErrorMessage(err));
        this.loading.set(false);
      },
    });
  }

  protected paidText(slip: Payslip): string {
    return slip.paid_on
      ? formatDate(slip.paid_on, this.i18n.lang())
      : this.i18n.t('staff.pay.notPaid');
  }

  protected download(slip: Payslip): void {
    this.error.set(null);
    this.api.downloadPayslip(slip).subscribe({
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });
  }
}
