import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { catchError, of, switchMap, tap } from 'rxjs';

import { apiErrorMessage } from '../../core/api/api-error';
import {
  FeeReceiptsApi,
  RECEIPT_STATUSES,
  ReceiptPage,
  ReceiptStatus,
  ReceiptSubmission,
} from '../../core/api/fee-receipts.api';
import { I18n } from '../../core/i18n/i18n';
import { Confirm } from '../../core/ui/confirm';
import { formatDate } from '../../core/ui/dates';
import { Drawer } from '../../core/ui/drawer';
import { formatPaise } from '../../core/ui/money';
import { value } from './fee-labels';
import { FeeToolsNav } from './fee-tools-nav';
import { receiptErrorKey, receiptStatusClass } from './receipt-model';

const PAGE_SIZE = 25;
const REASON_MAX = 200;

/**
 * Staff queue of receipts that parents uploaded. Nothing is approved automatically: a person
 * looks at the screenshot, then approves (which records the payment) or rejects with a reason.
 */
@Component({
  selector: 'sms-receipts-page',
  imports: [FeeToolsNav, Drawer],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './receipts-page.html',
  styleUrl: './receipts-page.css',
})
export class ReceiptsPage {
  private readonly api = inject(FeeReceiptsApi);
  private readonly confirm = inject(Confirm);
  private readonly destroyRef = inject(DestroyRef);
  protected readonly i18n = inject(I18n);
  protected readonly money = formatPaise;
  protected readonly statusClass = receiptStatusClass;
  protected readonly statuses = RECEIPT_STATUSES;
  protected readonly reasonMax = REASON_MAX;
  protected readonly dateText = (iso: string | null): string => formatDate(iso, this.i18n.lang());

  protected readonly status = signal<ReceiptStatus | ''>('pending');
  protected readonly page = signal(1);
  private readonly reloadTick = signal(0);

  protected readonly data = signal<ReceiptPage | null>(null);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly notice = signal<string | null>(null);

  protected readonly total = computed(() => this.data()?.total ?? 0);
  protected readonly from = computed(() =>
    this.total() ? (this.page() - 1) * PAGE_SIZE + 1 : 0,
  );
  protected readonly to = computed(() => Math.min(this.page() * PAGE_SIZE, this.total()));

  protected readonly active = signal<ReceiptSubmission | null>(null);
  protected readonly imageUrl = signal<string | null>(null);
  protected readonly imageLoading = signal(false);
  protected readonly imageFailed = signal(false);
  protected readonly reason = signal('');
  protected readonly reasonError = signal(false);
  protected readonly busy = signal(false);
  protected readonly drawerError = signal<string | null>(null);

  constructor() {
    toObservable(
      computed(() => ({ status: this.status(), page: this.page(), tick: this.reloadTick() })),
    )
      .pipe(
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap((s) =>
          this.api.list(s.status, s.page, PAGE_SIZE).pipe(
            catchError((err: unknown) => {
              this.error.set(apiErrorMessage(err));
              return of(null);
            }),
          ),
        ),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        this.data.set(res);
        this.loading.set(false);
      });

    // The screenshot is fetched with the auth header, then shown through an object URL.
    toObservable(this.active)
      .pipe(
        tap(() => {
          this.setImage(null);
          this.imageFailed.set(false);
        }),
        switchMap((s) => {
          if (!s) return of(null);
          this.imageLoading.set(true);
          return this.api.image(s.id).pipe(
            catchError(() => {
              this.imageFailed.set(true);
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((blob) => {
        this.imageLoading.set(false);
        if (blob) this.setImage(URL.createObjectURL(blob));
      });

    this.destroyRef.onDestroy(() => {
      const url = this.imageUrl();
      if (url) URL.revokeObjectURL(url);
    });
  }

  protected statusText(status: ReceiptStatus): string {
    return this.i18n.t(`receipts.status.${status}`);
  }

  protected onStatus(event: Event): void {
    this.status.set(value(event) as ReceiptStatus | '');
    this.page.set(1);
  }

  protected onReason(event: Event): void {
    this.reason.set(value(event));
    this.reasonError.set(false);
  }

  protected open(s: ReceiptSubmission): void {
    this.reason.set('');
    this.reasonError.set(false);
    this.drawerError.set(null);
    this.active.set(s);
  }

  protected close(): void {
    if (this.busy()) return;
    this.active.set(null);
  }

  protected async approve(s: ReceiptSubmission): Promise<void> {
    if (this.busy()) return;
    const ok = await this.confirm.ask(
      this.i18n.t('receipts.review.confirmApprove', {
        amount: this.money(s.amount_paise),
        invoice: s.invoice_no,
        utr: s.utr_number,
      }),
      'receipts.review.confirmAction',
      false,
    );
    if (!ok) return;
    this.busy.set(true);
    this.drawerError.set(null);
    this.api.approve(s.id).subscribe({
      next: () => {
        this.busy.set(false);
        this.active.set(null);
        this.notice.set(this.i18n.t('receipts.page.approved'));
        this.reloadTick.update((t) => t + 1);
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.drawerError.set(this.messageFor(err));
      },
    });
  }

  protected reject(s: ReceiptSubmission): void {
    if (this.busy()) return;
    const text = this.reason().trim();
    if (!text) {
      this.reasonError.set(true);
      return;
    }
    this.busy.set(true);
    this.drawerError.set(null);
    this.api.reject(s.id, text).subscribe({
      next: () => {
        this.busy.set(false);
        this.active.set(null);
        this.notice.set(this.i18n.t('receipts.page.rejected'));
        this.reloadTick.update((t) => t + 1);
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.drawerError.set(this.messageFor(err));
      },
    });
  }

  protected prev(): void {
    this.page.set(Math.max(1, this.page() - 1));
  }

  protected next(): void {
    if (this.to() < this.total()) this.page.set(this.page() + 1);
  }

  private messageFor(err: unknown): string {
    const key = receiptErrorKey(err);
    return key ? this.i18n.t(key) : apiErrorMessage(err);
  }

  private setImage(url: string | null): void {
    const old = this.imageUrl();
    if (old) URL.revokeObjectURL(old);
    this.imageUrl.set(url);
  }
}
