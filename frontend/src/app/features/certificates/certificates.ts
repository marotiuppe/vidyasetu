import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink, RouterOutlet } from '@angular/router';
import { catchError, debounceTime, of, switchMap, tap } from 'rxjs';

import {
  CERTIFICATE_TYPES,
  Certificate,
  CertificateFilters,
  CertificateType,
  CertificatesApi,
} from '../../core/api/certificates.api';
import { apiErrorMessage } from '../../core/api/api-error';
import { I18n } from '../../core/i18n/i18n';
import { Drawer } from '../../core/ui/drawer';
import { formatDate } from '../../core/ui/dates';
import {
  certificateStatusBadge,
  certificateStatusKey,
  certificateTypeKey,
} from './certificate-labels';

const PAGE_SIZE = 25;

interface Filters {
  q: string;
  type: CertificateType | '';
  page: number;
}

/** Student certificates: search and filter the register, and open one (or issue a new one) in the side panel. */
@Component({
  selector: 'sms-certificates-page',
  imports: [Drawer, RouterLink, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './certificates.html',
  styleUrl: './certificates.css',
})
export class CertificatesPage {
  private readonly api = inject(CertificatesApi);
  private readonly nav = inject(Router);
  private readonly here = inject(ActivatedRoute);
  protected readonly i18n = inject(I18n);

  protected readonly types = CERTIFICATE_TYPES;
  protected readonly typeKey = certificateTypeKey;
  protected readonly statusKey = certificateStatusKey;
  protected readonly statusBadge = certificateStatusBadge;
  protected readonly dateText = (value: string | null) => formatDate(value, this.i18n.lang());

  protected readonly filters = signal<Filters>({ q: '', type: '', page: 1 });
  protected readonly items = signal<Certificate[]>([]);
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
    toObservable(computed(() => ({ f: this.filters(), tick: this.reloadTick() })))
      .pipe(
        debounceTime(250),
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap(({ f }) => {
          const filters: CertificateFilters = { q: f.q, type: f.type };
          return this.api.list(filters, f.page, PAGE_SIZE).pipe(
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

  protected closeDetail(): void {
    void this.nav.navigate(['./'], { relativeTo: this.here });
  }

  /** The certificate may have changed (cancelled, or a new one issued) while the panel was open. */
  protected detailClosed(): void {
    this.detailOpen.set(false);
    this.reloadTick.update((n) => n + 1);
  }

  protected onSearch(e: Event): void {
    this.patch({ q: (e.target as HTMLInputElement).value });
  }

  protected onType(e: Event): void {
    this.patch({ type: (e.target as HTMLSelectElement).value as CertificateType | '' });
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
