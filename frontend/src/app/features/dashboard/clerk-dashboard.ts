import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DashboardData } from '../../core/api/dashboard.api';
import { Notice } from '../../core/api/notices.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, localeOf } from '../../core/ui/dates';
import { Kpi, KpiCards } from './kpi-cards';
import { NewsBoards } from './news-boards';

/** A clerk's home: applications waiting, admissions by stage, classes and certificates. */
@Component({
  selector: 'sms-clerk-dashboard',
  imports: [KpiCards, NewsBoards, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './clerk-dashboard.html',
  styleUrls: ['./dashboard-boards.css', './dashboard-charts.css', './staff-boards.css'],
})
export class ClerkDashboard {
  protected readonly i18n = inject(I18n);

  readonly data = input.required<DashboardData>();
  readonly notices = input<Notice[] | null>(null);
  /** Whether the viewer may open a screen. */
  readonly can = input.required<(path: string) => boolean>();

  protected readonly pipeline = computed(() => this.bars(this.data().pipeline, (s) => s.value));
  protected readonly strength = computed(() =>
    this.bars(this.data().class_strength, (c) => c.students),
  );

  protected readonly kpis = computed<Kpi[]>(() => {
    const data = this.data();
    const oldest = data.enquiries?.[0];
    return data.stats.map((stat): Kpi => {
      const base = {
        key: stat.key,
        label: this.i18n.t(`app.dash.stat.${stat.key}`),
        value: this.num(stat.value),
      };
      switch (stat.key) {
        case 'open_admissions':
          return {
            ...base,
            tone: 'communication',
            icon: 'idcard',
            note: oldest
              ? this.i18n.t('app.dash.office.oldest', { date: this.date(oldest.date) })
              : this.i18n.t('app.dash.office.noneWaiting'),
            link: this.link('/admissions'),
          };
        case 'not_enrolled':
          return {
            ...base,
            tone: stat.value ? 'alert' : 'academics',
            icon: 'users',
            note: this.i18n.t(stat.value ? 'app.dash.office.place' : 'app.dash.office.allPlaced'),
            link: this.link('/students'),
          };
        case 'certificates_month':
          return {
            ...base,
            tone: 'finance',
            icon: 'cap',
            note: this.i18n.t('app.dash.office.thisMonth'),
            link: this.link('/certificates'),
          };
        default:
          return {
            ...base,
            tone: 'people',
            icon: 'users',
            note: this.i18n.t('app.dash.office.active'),
            link: this.link('/students'),
          };
      }
    });
  });

  /** Rows with a bar width relative to the largest. */
  private bars<T>(rows: T[] | null, value: (row: T) => number): (T & { width: number })[] {
    const list = rows ?? [];
    const top = Math.max(...list.map(value), 0);
    return list.map((row) => ({ ...row, width: top ? (value(row) * 100) / top : 0 }));
  }

  private link(path: string): string | null {
    return this.can()(path) ? path : null;
  }

  protected num(value: number): string {
    return new Intl.NumberFormat(localeOf(this.i18n.lang())).format(value);
  }

  protected date(value: string): string {
    return formatDate(value, this.i18n.lang());
  }
}
