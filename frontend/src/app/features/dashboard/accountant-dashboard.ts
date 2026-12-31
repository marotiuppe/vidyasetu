import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DashboardData } from '../../core/api/dashboard.api';
import { Notice } from '../../core/api/notices.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, localeOf } from '../../core/ui/dates';
import { formatPaise } from '../../core/ui/money';
import { Kpi, KpiCards } from './kpi-cards';
import { NewsBoards } from './news-boards';

/** An accountant's home: money in, money overdue and whom to remind. */
@Component({
  selector: 'sms-accountant-dashboard',
  imports: [KpiCards, NewsBoards, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './accountant-dashboard.html',
  styleUrls: [
    './dashboard-boards.css',
    './dashboard-charts.css',
    './staff-boards.css',
    './accountant-dashboard.css',
  ],
})
export class AccountantDashboard {
  protected readonly i18n = inject(I18n);

  readonly data = input.required<DashboardData>();
  readonly notices = input<Notice[] | null>(null);
  /** Whether the viewer may open a screen. */
  readonly can = input.required<(path: string) => boolean>();

  protected readonly collectedShare = computed(() => {
    const fees = this.data().fee_summary;
    return fees && fees.billed_paise > 0
      ? Math.round((fees.collected_paise * 100) / fees.billed_paise)
      : null;
  });

  protected readonly methods = computed(() => this.bars(this.data().month_methods));
  protected readonly classDues = computed(() => this.bars(this.data().class_dues));

  protected readonly months = computed(() => {
    const months = this.data().fee_months ?? [];
    const top = Math.max(...months.map((m) => m.amount_paise), 0);
    const locale = localeOf(this.i18n.lang());
    const short = new Intl.NumberFormat(locale, {
      style: 'currency',
      currency: 'INR',
      notation: 'compact',
      maximumFractionDigits: 1,
    });
    return months.map((m) => {
      const day = new Date(`${m.month}-01T00:00:00`);
      return {
        month: m.month,
        height: top ? (m.amount_paise * 100) / top : 0,
        short: short.format(m.amount_paise / 100),
        name: day.toLocaleDateString(locale, { month: 'short' }),
        label: `${day.toLocaleDateString(locale, { month: 'long', year: 'numeric' })}: ${formatPaise(m.amount_paise)}`,
      };
    });
  });
  protected readonly hasMonths = computed(() => this.months().some((m) => m.height > 0));

  protected readonly kpis = computed<Kpi[]>(() => {
    const data = this.data();
    const share = this.collectedShare();
    const receipts = (data.month_methods ?? []).reduce((sum, m) => sum + m.receipts, 0);
    return data.stats.map((stat): Kpi => {
      const base = {
        key: stat.key,
        label: this.i18n.t(`app.dash.stat.${stat.key}`),
        value: this.money(stat.value),
        link: this.link('/fees'),
      };
      switch (stat.key) {
        case 'collected_today_paise':
          return {
            ...base,
            tone: 'finance',
            icon: 'wallet',
            note: stat.value ? '' : this.i18n.t('app.dash.acc.noneToday'),
          };
        case 'collected_month_paise':
          return {
            ...base,
            tone: 'academics',
            icon: 'chart',
            note: this.i18n.t('app.dash.acc.receipts', { count: this.num(receipts) }),
          };
        case 'dues_paise':
          return {
            ...base,
            tone: 'communication',
            icon: 'receipt',
            note:
              share === null
                ? ''
                : this.i18n.t('app.dash.acc.collectedShare', { percent: this.num(share) }),
          };
        default:
          return {
            ...base,
            // The card leads with the money; the number of invoices is the note.
            label: this.i18n.t('app.dash.overdue'),
            value: this.money(data.fee_summary?.overdue_paise ?? 0),
            tone: stat.value ? 'alert' : 'people',
            icon: 'history',
            note: this.i18n.t('app.dash.acc.invoices', { count: this.num(stat.value) }),
          };
      }
    });
  });

  /** Rows with a bar width relative to the largest amount. */
  private bars<T extends { amount_paise: number }>(rows: T[] | null): (T & { width: number })[] {
    const list = rows ?? [];
    const top = Math.max(...list.map((r) => r.amount_paise), 0);
    return list.map((r) => ({ ...r, width: top ? (r.amount_paise * 100) / top : 0 }));
  }

  private link(path: string): string | null {
    return this.can()(path) ? path : null;
  }

  protected num(value: number): string {
    return new Intl.NumberFormat(localeOf(this.i18n.lang())).format(value);
  }

  protected money(paise: number): string {
    return formatPaise(paise);
  }

  protected date(value: string): string {
    return formatDate(value, this.i18n.lang());
  }
}
