import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { catchError, debounceTime, of, switchMap, tap } from 'rxjs';

import { apiErrorMessage } from '../../core/api/api-error';
import { Loan, LoanFilter, LibraryApi, LoanRules } from '../../core/api/library.api';
import { I18n } from '../../core/i18n/i18n';
import { Drawer } from '../../core/ui/drawer';
import { formatDate } from '../../core/ui/dates';
import { formatPaise } from '../../core/ui/money';
import { LoanPanel } from './loan-panel';
import { LOAN_FILTERS, loanFilterKey, loanStateBadge, loanStateKey } from './library-labels';

const PAGE_SIZE = 25;

interface Filters {
  status: LoanFilter;
  q: string;
  page: number;
}

/** Loans for managers: filter by status, search, and open one to return it, mark it lost or take a fine. */
@Component({
  selector: 'sms-loans-page',
  imports: [Drawer, LoanPanel],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './loans-page.html',
  styleUrl: './library.css',
})
export class LoansPage {
  private readonly api = inject(LibraryApi);
  protected readonly i18n = inject(I18n);

  protected readonly statuses = LOAN_FILTERS;
  protected readonly filterKey = loanFilterKey;
  protected readonly stateKey = loanStateKey;
  protected readonly stateBadge = loanStateBadge;
  protected readonly money = formatPaise;
  protected readonly dateText = (value: string | null) =>
    value ? formatDate(value, this.i18n.lang()) : '—';

  protected readonly filters = signal<Filters>({ status: 'open', q: '', page: 1 });
  protected readonly items = signal<Loan[]>([]);
  protected readonly total = signal(0);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly rules = signal<LoanRules | null>(null);
  protected readonly selected = signal<Loan | null>(null);
  private readonly reloadTick = signal(0);

  protected readonly from = computed(() =>
    this.total() ? (this.filters().page - 1) * PAGE_SIZE + 1 : 0,
  );
  protected readonly to = computed(() => Math.min(this.filters().page * PAGE_SIZE, this.total()));

  constructor() {
    this.api.rules().subscribe({
      next: (rules) => this.rules.set(rules),
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });

    toObservable(computed(() => ({ f: this.filters(), tick: this.reloadTick() })))
      .pipe(
        debounceTime(250),
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap(({ f }) =>
          this.api.loans({ status: f.status, q: f.q }, f.page, PAGE_SIZE).pipe(
            catchError((err: unknown) => {
              this.error.set(apiErrorMessage(err));
              return of(null);
            }),
          ),
        ),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        this.items.set(res?.items ?? []);
        this.total.set(res?.total ?? 0);
        this.loading.set(false);
      });
  }

  protected reload(): void {
    this.reloadTick.update((n) => n + 1);
  }

  /** A loan changed in the panel: keep the panel on it and refresh the list (the row may leave the filter). */
  protected onChanged(loan: Loan): void {
    this.selected.set(loan);
    this.reload();
  }

  protected onSearch(e: Event): void {
    this.patch({ q: (e.target as HTMLInputElement).value });
  }

  protected onStatus(e: Event): void {
    this.patch({ status: (e.target as HTMLSelectElement).value as LoanFilter });
  }

  protected prev(): void {
    this.filters.update((f) => ({ ...f, page: Math.max(1, f.page - 1) }));
  }

  protected next(): void {
    if (this.to() < this.total()) this.filters.update((f) => ({ ...f, page: f.page + 1 }));
  }

  private patch(change: Partial<Filters>): void {
    this.filters.update((f) => ({ ...f, ...change, page: 1 }));
  }
}
