import { ChangeDetectionStrategy, Component, inject, input } from '@angular/core';

import { Payslip } from '../../core/api/staff.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { formatPaise } from '../../core/ui/money';
import { daysText, kindKey, modeKey } from './staff-labels';

/** One payslip: its salary lines (as they were when the run was made) and the pay summary. */
@Component({
  selector: 'sms-payslip-lines',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './payslip-lines.html',
  styleUrl: './staff-table.css',
})
export class PayslipLines {
  protected readonly i18n = inject(I18n);

  readonly slip = input.required<Payslip>();

  protected readonly kindKey = kindKey;
  protected readonly modeKey = modeKey;
  protected readonly formatPaise = formatPaise;
  protected readonly daysText = daysText;

  protected paidText(slip: Payslip): string {
    if (!slip.paid_on) return this.i18n.t('staff.pay.notPaid');
    const date = formatDate(slip.paid_on, this.i18n.lang());
    const mode = slip.payment_mode ? this.i18n.t(modeKey(slip.payment_mode)) : '';
    return mode ? `${date} · ${mode}` : date;
  }
}
