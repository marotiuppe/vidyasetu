import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { catchError, of, switchMap, tap } from 'rxjs';

import { apiErrorMessage } from '../../core/api/api-error';
import {
  FeesApi,
  Invoice,
  InvoiceStatus,
  Payment,
  PaymentMethod,
  StudentFees,
} from '../../core/api/fees.api';
import { FeeReceiptsApi, ReceiptInfo } from '../../core/api/fee-receipts.api';
import { Student, StudentsApi } from '../../core/api/students.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { Icon } from '../../core/ui/icon';
import { formatPaise } from '../../core/ui/money';
import { invoiceStatusClass, value } from './fee-labels';
import { ReceiptSubmissions } from './receipt-submissions';
import { ReceiptUpload } from './receipt-upload';

/** Parent and student view: summary, invoices (with line items) and payment receipts. */
@Component({
  selector: 'sms-my-fees',
  imports: [Icon, ReceiptUpload, ReceiptSubmissions],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './my-fees.html',
  styleUrl: './my-fees.css',
})
export class MyFees {
  private readonly api = inject(FeesApi);
  private readonly students = inject(StudentsApi);
  private readonly receipts = inject(FeeReceiptsApi);
  protected readonly i18n = inject(I18n);
  protected readonly formatDate = formatDate;

  protected readonly money = formatPaise;
  protected readonly statusClass = invoiceStatusClass;

  protected readonly children = signal<Student[]>([]);
  protected readonly childId = signal(0);
  protected readonly childrenLoading = signal(true);
  protected readonly fees = signal<StudentFees | null>(null);
  protected readonly loading = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly childName = computed(
    () => this.children().find((c) => c.id === this.childId())?.full_name ?? '',
  );

  protected readonly receiptInfo = signal<ReceiptInfo | null>(null);
  protected readonly uploadFor = signal<Invoice | null>(null);
  protected readonly receiptsTick = signal(0);
  protected readonly notice = signal<string | null>(null);

  constructor() {
    this.receipts.info().subscribe({
      next: (info) => this.receiptInfo.set(info),
      error: () => this.receiptInfo.set(null),
    });

    this.students.list({}, 1, 100).subscribe({
      next: (page) => {
        this.children.set(page.items);
        this.childId.set(page.items[0]?.id ?? 0);
        this.childrenLoading.set(false);
      },
      error: (err: unknown) => {
        this.error.set(apiErrorMessage(err));
        this.childrenLoading.set(false);
      },
    });

    toObservable(this.childId)
      .pipe(
        tap(() => this.fees.set(null)),
        switchMap((id) => {
          if (!id) return of(null);
          this.loading.set(true);
          return this.api.studentFees(id).pipe(
            catchError((err: unknown) => {
              this.error.set(apiErrorMessage(err));
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        this.fees.set(res);
        this.loading.set(false);
      });
  }

  protected pickChild(event: Event): void {
    this.error.set(null);
    this.childId.set(Number(value(event)));
  }

  protected methodText(method: PaymentMethod): string {
    return this.i18n.t(`fees.daily.method.${method}`);
  }

  protected statusText(status: InvoiceStatus): string {
    return this.i18n.t(`fees.daily.status.${status}`);
  }

  protected receipt(p: Payment): void {
    this.error.set(null);
    this.api
      .downloadReceipt(p)
      .subscribe({ error: (err: unknown) => this.error.set(apiErrorMessage(err)) });
  }

  /** Upload is offered while the school has switched it on and the invoice still has a balance due. */
  protected canUpload(inv: Invoice): boolean {
    return (
      !!this.receiptInfo()?.enabled &&
      inv.balance_paise > 0 &&
      (inv.status === 'unpaid' || inv.status === 'partial')
    );
  }

  protected openUpload(inv: Invoice): void {
    this.notice.set(null);
    this.error.set(null);
    this.uploadFor.set(inv);
  }

  protected closeUpload(): void {
    this.uploadFor.set(null);
  }

  protected uploaded(): void {
    this.uploadFor.set(null);
    this.notice.set(this.i18n.t('receipts.upload.done'));
    this.receiptsTick.update((t) => t + 1);
  }
}
