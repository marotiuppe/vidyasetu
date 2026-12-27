import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink, RouterOutlet } from '@angular/router';
import { catchError, debounceTime, of, switchMap, tap } from 'rxjs';

import { AcademicsApi, Branch } from '../../core/api/academics.api';
import { apiErrorMessage } from '../../core/api/api-error';
import { StaffApi, StaffMember } from '../../core/api/staff.api';
import { AuthService } from '../../core/auth/auth.service';
import { ROLE_LABEL_KEYS } from '../../core/layout/nav';
import { I18n } from '../../core/i18n/i18n';
import { Drawer } from '../../core/ui/drawer';

const PAGE_SIZE = 25;

interface Filters {
  q: string;
  branchId: number;
  page: number;
}

/** Staff directory. The owner sees every branch and can narrow to one; branch staff see their own. */
@Component({
  selector: 'sms-staff-directory',
  imports: [Drawer, RouterLink, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './staff-directory.html',
  styleUrl: './staff-table.css',
})
export class StaffDirectory {
  private readonly api = inject(StaffApi);
  private readonly academics = inject(AcademicsApi);
  private readonly auth = inject(AuthService);
  private readonly nav = inject(Router);
  private readonly here = inject(ActivatedRoute);
  protected readonly i18n = inject(I18n);

  protected readonly roleKeys = ROLE_LABEL_KEYS;
  /** A school owner sees every branch; branch-level staff see their own. */
  protected readonly canPickBranch = this.auth.user()?.branch_id == null;

  protected readonly branches = signal<Branch[]>([]);
  protected readonly filters = signal<Filters>({ q: '', branchId: 0, page: 1 });
  protected readonly items = signal<StaffMember[]>([]);
  protected readonly total = signal(0);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly detailOpen = signal(false);
  private readonly reloadTick = signal(0);

  protected readonly from = computed(() =>
    this.total() ? (this.filters().page - 1) * PAGE_SIZE + 1 : 0,
  );
  protected readonly to = computed(() => Math.min(this.filters().page * PAGE_SIZE, this.total()));

  constructor() {
    if (this.canPickBranch) {
      this.academics.activeBranches().subscribe({
        next: (b) => this.branches.set(b),
        error: () => undefined,
      });
    }

    toObservable(computed(() => ({ f: this.filters(), tick: this.reloadTick() })))
      .pipe(
        debounceTime(250),
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap(({ f }) =>
          this.api.list({ q: f.q, branch_id: f.branchId || null }, f.page, PAGE_SIZE).pipe(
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

  protected closeDetail(): void {
    void this.nav.navigate(['./'], { relativeTo: this.here });
  }

  /** The profile may have changed while it was open. */
  protected detailClosed(): void {
    this.detailOpen.set(false);
    this.reloadTick.update((n) => n + 1);
  }

  protected onSearch(e: Event): void {
    this.patch({ q: (e.target as HTMLInputElement).value });
  }

  protected onBranch(e: Event): void {
    this.patch({ branchId: Number((e.target as HTMLSelectElement).value) });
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
