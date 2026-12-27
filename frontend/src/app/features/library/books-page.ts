import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink, RouterOutlet } from '@angular/router';
import { catchError, debounceTime, of, switchMap, tap } from 'rxjs';

import { AcademicsApi, Branch } from '../../core/api/academics.api';
import { apiErrorMessage } from '../../core/api/api-error';
import { Book, BookFilters, LibraryApi, LoanRules } from '../../core/api/library.api';
import { AuthService } from '../../core/auth/auth.service';
import { LIBRARY_MANAGE_ROLES } from '../../core/auth/permissions';
import { I18n } from '../../core/i18n/i18n';
import { Drawer } from '../../core/ui/drawer';
import { formatPaise } from '../../core/ui/money';
import { Icon } from '../../core/ui/icon';

const PAGE_SIZE = 25;

interface Filters {
  q: string;
  category: string;
  branchId: number | null;
  page: number;
}

/**
 * The book catalogue: search and filter the titles, see the loan rules, and open a book (or add one)
 * in the side panel. Availability is shown to everyone who can read the catalogue.
 */
@Component({
  selector: 'sms-books-page',
  imports: [Drawer, Icon, RouterLink, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './books-page.html',
  styleUrl: './library.css',
})
export class BooksPage {
  private readonly api = inject(LibraryApi);
  private readonly academics = inject(AcademicsApi);
  private readonly auth = inject(AuthService);
  private readonly nav = inject(Router);
  private readonly here = inject(ActivatedRoute);
  protected readonly i18n = inject(I18n);

  protected readonly canManage = this.auth.hasRole(...LIBRARY_MANAGE_ROLES);
  /** School-wide accounts (owner) see every branch and pick one to filter by. */
  protected readonly schoolWide = this.auth.user()?.branch_id == null;
  protected readonly money = formatPaise;

  protected readonly filters = signal<Filters>({ q: '', category: '', branchId: null, page: 1 });
  protected readonly items = signal<Book[]>([]);
  protected readonly total = signal(0);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly rules = signal<LoanRules | null>(null);
  protected readonly rulesError = signal<string | null>(null);
  protected readonly branches = signal<Branch[]>([]);
  protected readonly detailOpen = signal(false);
  private readonly reloadTick = signal(0);

  /** Categories on this page, offered as suggestions for the category filter. */
  protected readonly categories = computed(() => {
    const seen = new Set<string>();
    for (const b of this.items()) if (b.category) seen.add(b.category);
    return [...seen].sort((a, b) => a.localeCompare(b));
  });

  protected readonly from = computed(() =>
    this.total() ? (this.filters().page - 1) * PAGE_SIZE + 1 : 0,
  );
  protected readonly to = computed(() => Math.min(this.filters().page * PAGE_SIZE, this.total()));

  constructor() {
    this.loadRules();
    if (this.schoolWide) {
      this.academics.activeBranches().subscribe({
        next: (list) => this.branches.set(list),
        error: () => this.branches.set([]),
      });
    }

    toObservable(computed(() => ({ f: this.filters(), tick: this.reloadTick() })))
      .pipe(
        debounceTime(250),
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap(({ f }) => {
          const filters: BookFilters = {
            q: f.q,
            category: f.category,
            branchId: f.branchId,
          };
          return this.api.books(filters, f.page, PAGE_SIZE).pipe(
            catchError((err: unknown) => {
              this.error.set(apiErrorMessage(err));
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        this.items.set(res?.items ?? []);
        this.total.set(res?.total ?? 0);
        this.loading.set(false);
      });
  }

  protected loadRules(): void {
    this.rulesError.set(null);
    this.api.rules().subscribe({
      next: (rules) => this.rules.set(rules),
      error: (err: unknown) => this.rulesError.set(apiErrorMessage(err)),
    });
  }

  /** Text for the fine rate: "No fines" when the school charges none. */
  protected fineText(paise: number): string {
    return paise > 0
      ? this.i18n.t('library.rules.finePerDayValue', { amount: formatPaise(paise) })
      : this.i18n.t('library.rules.noFines');
  }

  protected closeDetail(): void {
    void this.nav.navigate(['./'], { relativeTo: this.here });
  }

  /** The book may have changed (copies, loans, details) while the panel was open. */
  protected detailClosed(): void {
    this.detailOpen.set(false);
    this.reloadTick.update((n) => n + 1);
  }

  protected onSearch(e: Event): void {
    this.patch({ q: (e.target as HTMLInputElement).value });
  }

  protected onCategory(e: Event): void {
    this.patch({ category: (e.target as HTMLInputElement).value });
  }

  protected onBranch(e: Event): void {
    const id = Number((e.target as HTMLSelectElement).value);
    this.patch({ branchId: id || null });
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
