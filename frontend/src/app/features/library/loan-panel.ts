import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  input,
  output,
  signal,
} from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';

import { apiErrorMessage } from '../../core/api/api-error';
import { Loan, LibraryApi, LoanRules, LoanReturn } from '../../core/api/library.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { formatPaise, parseRupeesToPaise } from '../../core/ui/money';
import { loanStateBadge, loanStateKey } from './library-labels';

/**
 * One loan in the side panel: its facts, then the actions that still apply. An open loan can be
 * returned, or marked lost with a fine. A fine that is unpaid can be marked paid.
 */
@Component({
  selector: 'sms-loan-panel',
  imports: [ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './loan-panel.html',
  styleUrl: './library.css',
})
export class LoanPanel {
  private readonly api = inject(LibraryApi);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  readonly loan = input.required<Loan>();
  readonly rules = input<LoanRules | null>(null);
  /** The loan after an action (returned, lost, fine paid). */
  readonly changed = output<Loan>();

  protected readonly stateKey = loanStateKey;
  protected readonly stateBadge = loanStateBadge;
  protected readonly money = formatPaise;
  protected readonly dateText = (value: string | null) =>
    value ? formatDate(value, this.i18n.lang()) : '—';

  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly notice = signal<string | null>(null);

  protected readonly isOpen = computed(() => !this.loan().returned_on);
  /** Fine still owed on a returned or lost loan. */
  protected readonly fineDue = computed(
    () => this.loan().fine_paise > 0 && !this.loan().fine_paid_on,
  );
  /** Fine for a return today, estimated from the rate: the server works out the real one on return. */
  protected readonly estimatedFine = computed(() => {
    const rate = this.rules()?.fine_per_day_paise ?? 0;
    return rate > 0 ? this.loan().overdue_days * rate : 0;
  });

  protected readonly form = this.fb.group({
    lost: [false],
    fine: [''],
  });

  protected submitReturn(): void {
    if (this.busy()) return;
    this.error.set(null);
    this.notice.set(null);
    const v = this.form.getRawValue();
    const body: LoanReturn = { lost: v.lost };
    if (v.lost) {
      const paise = v.fine.trim() === '' ? 0 : parseRupeesToPaise(v.fine);
      if (paise === null) {
        this.error.set(this.i18n.t('library.loan.fineInvalid'));
        return;
      }
      body.fine_paise = paise;
    }
    this.busy.set(true);
    this.api.returnLoan(this.loan().id, body).subscribe({
      next: (loan) => {
        this.busy.set(false);
        this.form.reset({ lost: false, fine: '' });
        this.notice.set(
          this.i18n.t(
            loan.outcome === 'lost' ? 'library.loan.markedLost' : 'library.loan.returned',
          ),
        );
        this.changed.emit(loan);
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  protected markFinePaid(): void {
    if (this.busy()) return;
    this.error.set(null);
    this.notice.set(null);
    this.busy.set(true);
    this.api.markFinePaid(this.loan().id).subscribe({
      next: (loan) => {
        this.busy.set(false);
        this.notice.set(this.i18n.t('library.loan.finePaidNotice'));
        this.changed.emit(loan);
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }
}
