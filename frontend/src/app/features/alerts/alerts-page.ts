import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { Subject, catchError, of, switchMap, tap } from 'rxjs';

import { AlertItem, AlertPage, AlertsApi } from '../../core/api/alerts.api';
import { AlertsService } from '../../core/api/alerts.service';
import { apiErrorMessage } from '../../core/api/api-error';
import { I18n } from '../../core/i18n/i18n';
import { relativeDateText } from '../notices/notice-labels';
import { formatDate } from '../../core/ui/dates';
import { Icon } from '../../core/ui/icon';
import { formatPaise } from '../../core/ui/money';

const PAGE_SIZE = 20;

/** Where each kind of alert leads: the screen that holds the detail. */
const TARGET: Record<string, string> = {
  attendance_absent: '/attendance',
  homework: '/homework',
  notice: '/notices',
  result_published: '/results',
  fee_payment: '/fees',
  fee_due: '/fees',
};
const KNOWN_EVENTS = Object.keys(TARGET);

/** The in-app inbox of a parent or student: the school's alerts, newest first. */
@Component({
  selector: 'sms-alerts-page',
  imports: [Icon, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './alerts-page.html',
  styleUrl: './alerts-page.css',
})
export class AlertsPage {
  private readonly api = inject(AlertsApi);
  private readonly shared = inject(AlertsService);
  protected readonly i18n = inject(I18n);

  protected readonly unread = this.shared.unread;
  protected readonly unreadOnly = signal(false);
  protected readonly page = signal(1);
  protected readonly data = signal<AlertPage | null>(null);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly busy = signal(false);

  protected readonly items = computed(() => this.data()?.items ?? []);
  protected readonly total = computed(() => this.data()?.total ?? 0);
  protected readonly from = computed(() => (this.total() ? (this.page() - 1) * PAGE_SIZE + 1 : 0));
  protected readonly to = computed(() => Math.min(this.page() * PAGE_SIZE, this.total()));

  protected readonly unreadText = computed(() => {
    const n = this.unread();
    if (n === 0) return this.i18n.t('alerts.allRead');
    return n === 1 ? this.i18n.t('alerts.unreadOne') : this.i18n.t('alerts.unreadMany', { n });
  });

  /** Every load goes through here; a slow answer for an older filter is dropped. */
  private readonly reload = new Subject<void>();

  constructor() {
    this.reload
      .pipe(
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap(() =>
          this.api
            .list({
              unread_only: this.unreadOnly(),
              page: this.page(),
              page_size: PAGE_SIZE,
            })
            .pipe(
              catchError((err: unknown) => {
                this.error.set(apiErrorMessage(err));
                return of(null);
              }),
            ),
        ),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (res) {
          this.data.set(res);
          this.shared.unread.set(res.unread);
        }
        this.loading.set(false);
      });
    this.reload.next();
  }

  protected eventLabel(type: string): string {
    const known = KNOWN_EVENTS.includes(type);
    return this.i18n.t(known ? `alerts.event.${type}` : 'alerts.event.unknown');
  }

  protected linkFor(item: AlertItem): string {
    return TARGET[item.event_type] ?? '/';
  }

  /** The one-line message, filled from the values the server sent with the alert. */
  protected message(item: AlertItem): string {
    const p = item.params ?? {};
    const text = (key: string): string => (p[key] == null ? '' : String(p[key]));
    const date = (key: string): string => formatDate(text(key), this.i18n.lang());
    const t = this.i18n.t;
    switch (item.event_type) {
      case 'attendance_absent':
        return t('alerts.msg.attendance_absent', { date: date('date') });
      case 'homework':
        return text('subject')
          ? t('alerts.msg.homework', {
              subject: text('subject'),
              title: text('title'),
              due: date('due_date'),
            })
          : t('alerts.msg.homeworkNoSubject', { title: text('title'), due: date('due_date') });
      case 'notice':
        return t('alerts.msg.notice', { title: text('title') });
      case 'result_published':
        return text('term')
          ? t('alerts.msg.result_publishedTerm', { exam: text('exam'), term: text('term') })
          : t('alerts.msg.result_published', { exam: text('exam') });
      case 'fee_payment':
        return t('alerts.msg.fee_payment', {
          amount: formatPaise(Number(p['amount_paise'] ?? 0)),
          receipt: text('receipt_no'),
        });
      case 'fee_due':
        return t('alerts.msg.fee_due', {
          title: text('title'),
          invoice: text('invoice_no'),
          balance: formatPaise(Number(p['balance_paise'] ?? 0)),
          due: date('due_date'),
        });
      default:
        return t('alerts.msg.fallback');
    }
  }

  protected when(value: string): string {
    return relativeDateText(value, this.i18n.t, this.i18n.lang());
  }

  protected onUnreadOnly(event: Event): void {
    this.unreadOnly.set((event.target as HTMLInputElement).checked);
    this.page.set(1);
    this.reload.next();
  }

  protected prev(): void {
    if (this.page() <= 1) return;
    this.page.update((p) => p - 1);
    this.reload.next();
  }

  protected next(): void {
    if (this.to() >= this.total()) return;
    this.page.update((p) => p + 1);
    this.reload.next();
  }

  /** Marks one alert read. The "Open" link calls it too; a read alert is left alone. */
  protected markRead(item: AlertItem): void {
    if (item.read_at) return;
    this.api.markRead(item.id).subscribe({
      next: () => {
        this.shared.refresh();
        if (this.unreadOnly()) {
          this.reload.next();
          return;
        }
        const now = new Date().toISOString();
        this.data.update((d) =>
          d
            ? {
                ...d,
                items: d.items.map((i) => (i.id === item.id ? { ...i, read_at: now } : i)),
              }
            : d,
        );
        this.shared.unread.update((n) => Math.max(0, n - 1));
      },
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });
  }

  protected markAll(): void {
    if (this.busy() || this.unread() === 0) return;
    this.busy.set(true);
    this.api.markAllRead().subscribe({
      next: () => {
        this.busy.set(false);
        this.shared.unread.set(0);
        this.shared.refresh();
        this.reload.next();
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }
}
