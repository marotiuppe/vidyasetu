import {
  ChangeDetectionStrategy,
  Component,
  OnInit,
  inject,
  input,
  output,
  signal,
} from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';

import { apiErrorMessage } from '../../core/api/api-error';
import { Invoice } from '../../core/api/fees.api';
import {
  FeeReceiptsApi,
  ReceiptInfo,
  ReceiptSubmission,
} from '../../core/api/fee-receipts.api';
import { I18n } from '../../core/i18n/i18n';
import { todayIst } from '../../core/ui/dates';
import { Drawer } from '../../core/ui/drawer';
import { formatPaise, paiseToInput, parseRupeesToPaise } from '../../core/ui/money';
import {
  RECEIPT_FILE_ACCEPT,
  fileProblem,
  isValidUtr,
  normalizeUtr,
  receiptErrorKey,
} from './receipt-model';

type Field = 'amount' | 'utr' | 'paidOn' | 'file';

/** Parent form to send a screenshot of a UPI or bank payment for one unpaid invoice. Opens in a drawer. */
@Component({
  selector: 'sms-receipt-upload',
  imports: [ReactiveFormsModule, Drawer],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './receipt-upload.html',
  styleUrl: './receipt-upload.css',
})
export class ReceiptUpload implements OnInit {
  private readonly api = inject(FeeReceiptsApi);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);
  protected readonly money = formatPaise;

  readonly invoice = input.required<Invoice>();
  readonly info = input.required<ReceiptInfo>();
  readonly closed = output<void>();
  readonly submitted = output<ReceiptSubmission>();

  protected readonly maxDate = todayIst();
  protected readonly fileAccept = RECEIPT_FILE_ACCEPT;
  protected readonly form = this.fb.group({
    amount: '',
    utr: '',
    paidOn: todayIst(),
  });

  protected readonly file = signal<File | null>(null);
  protected readonly errors = signal<Partial<Record<Field, string>>>({});
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);

  ngOnInit(): void {
    // Prefill the full balance; the parent changes it when paying part of the dues.
    this.form.controls.amount.setValue(paiseToInput(this.invoice().balance_paise));
  }

  protected onFile(event: Event): void {
    const el = event.target as HTMLInputElement;
    this.file.set(el.files?.[0] ?? null);
    this.errors.set({});
  }

  protected clearErrors(): void {
    this.errors.set({});
  }

  protected submit(): void {
    if (this.busy()) return;
    this.error.set(null);
    const found = this.check();
    this.errors.set(found);
    if (Object.keys(found).length > 0) return;

    const raw = this.form.getRawValue();
    const paise = parseRupeesToPaise(raw.amount);
    const file = this.file();
    if (paise === null || file === null) return;

    this.busy.set(true);
    this.api
      .submit({
        invoice_id: this.invoice().id,
        amount_paise: paise,
        utr_number: normalizeUtr(raw.utr),
        paid_on: raw.paidOn,
        file,
      })
      .subscribe({
        next: (sent) => {
          this.busy.set(false);
          this.submitted.emit(sent);
        },
        error: (err: unknown) => {
          this.busy.set(false);
          const key = receiptErrorKey(err);
          this.error.set(key ? this.i18n.t(key) : apiErrorMessage(err));
        },
      });
  }

  private check(): Partial<Record<Field, string>> {
    const out: Partial<Record<Field, string>> = {};
    const raw = this.form.getRawValue();
    const balance = this.invoice().balance_paise;
    const paise = parseRupeesToPaise(raw.amount);
    if (paise === null || paise <= 0) {
      out.amount = this.i18n.t('receipts.error.amount');
    } else if (paise > balance) {
      out.amount = this.i18n.t('receipts.error.amountTooHigh', { amount: this.money(balance) });
    }
    if (!isValidUtr(raw.utr)) out.utr = this.i18n.t('receipts.error.utr');
    if (!raw.paidOn || raw.paidOn > this.maxDate) out.paidOn = this.i18n.t('receipts.error.paidOn');
    const problem = fileProblem(this.file());
    if (problem) out.file = this.i18n.t(`receipts.error.${problem}`);
    return out;
  }
}
