import { ChangeDetectionStrategy, Component, inject, input, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { catchError, of, switchMap, tap } from 'rxjs';

import { apiErrorMessage } from '../../core/api/api-error';
import { FeeReceiptsApi, ReceiptSubmission } from '../../core/api/fee-receipts.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { formatPaise } from '../../core/ui/money';
import { receiptStatusClass } from './receipt-model';

const PAGE_SIZE = 50;

/** Parent view: the receipts the family has sent, with their status. Reloads when `refresh` changes. */
@Component({
  selector: 'sms-receipt-submissions',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './receipt-submissions.html',
})
export class ReceiptSubmissions {
  private readonly api = inject(FeeReceiptsApi);
  protected readonly i18n = inject(I18n);
  protected readonly money = formatPaise;
  protected readonly statusClass = receiptStatusClass;
  protected readonly dateText = (iso: string | null): string => formatDate(iso, this.i18n.lang());

  /** Bump this to reload the list, for example after a new upload. */
  readonly refresh = input(0);

  protected readonly items = signal<ReceiptSubmission[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);

  constructor() {
    toObservable(this.refresh)
      .pipe(
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap(() =>
          this.api.list('', 1, PAGE_SIZE).pipe(
            catchError((err: unknown) => {
              this.error.set(apiErrorMessage(err));
              return of(null);
            }),
          ),
        ),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (res) this.items.set(res.items);
        this.loading.set(false);
      });
  }

  protected statusText(status: ReceiptSubmission['status']): string {
    return this.i18n.t(`receipts.status.${status}`);
  }
}
