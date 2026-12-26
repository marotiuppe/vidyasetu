import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subject, catchError, of, switchMap, tap } from 'rxjs';

import { apiErrorMessage } from '../../core/api/api-error';
import { Loan, LibraryApi } from '../../core/api/library.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { formatPaise } from '../../core/ui/money';
import { loanStateBadge, loanStateKey } from './library-labels';

/**
 * Books the signed-in person has out (staff), and the books their child has out (parents).
 * Read-only: returns are done at the library desk.
 */
@Component({
  selector: 'sms-my-loans',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './my-loans.html',
  styleUrl: './library.css',
})
export class MyLoansPage {
  private readonly api = inject(LibraryApi);
  protected readonly i18n = inject(I18n);

  protected readonly stateKey = loanStateKey;
  protected readonly stateBadge = loanStateBadge;
  protected readonly money = formatPaise;
  protected readonly dateText = (value: string | null) =>
    value ? formatDate(value, this.i18n.lang()) : '—';

  protected readonly items = signal<Loan[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  private readonly retry$ = new Subject<void>();

  constructor() {
    this.retry$
      .pipe(
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap(() =>
          this.api.myLoans().pipe(
            catchError((err: unknown) => {
              this.error.set(apiErrorMessage(err));
              return of<Loan[] | null>(null);
            }),
          ),
        ),
        takeUntilDestroyed(),
      )
      .subscribe((list) => {
        this.items.set(list ?? []);
        this.loading.set(false);
      });
    this.retry$.next();
  }

  protected retry(): void {
    this.retry$.next();
  }
}
