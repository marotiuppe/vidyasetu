import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DashboardData } from '../../core/api/dashboard.api';
import { Notice } from '../../core/api/notices.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, localeOf } from '../../core/ui/dates';
import { Kpi, KpiCards } from './kpi-cards';
import { markCurrent } from './lessons';
import { NewsBoards } from './news-boards';

/** A teacher's home: today's periods, the registers to take and the homework that is open. */
@Component({
  selector: 'sms-teacher-dashboard',
  imports: [KpiCards, NewsBoards, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './teacher-dashboard.html',
  styleUrls: [
    './dashboard-boards.css',
    './dashboard-charts.css',
    './staff-boards.css',
    './teacher-dashboard.css',
  ],
})
export class TeacherDashboard {
  protected readonly i18n = inject(I18n);

  readonly data = input.required<DashboardData>();
  readonly notices = input<Notice[] | null>(null);
  /** Whether the viewer may open a screen. */
  readonly can = input.required<(path: string) => boolean>();

  protected readonly periods = computed(() => {
    const periods = this.data().periods;
    return periods ? markCurrent(periods) : null;
  });
  protected readonly registers = computed(() =>
    (this.data().registers ?? []).map((r) => ({
      ...r,
      percent: r.marked ? Math.round((r.present * 100) / r.marked) : 0,
    })),
  );
  protected readonly week = computed(() => {
    const load = this.data().week_load ?? [];
    const top = Math.max(...load.map((d) => d.periods), 0);
    const locale = localeOf(this.i18n.lang());
    const today = new Date().toLocaleDateString('en-US', {
      timeZone: 'Asia/Kolkata',
      weekday: 'short',
    });
    return load.map((d) => {
      // 1 January 2024 was a Monday.
      const day = new Date(2024, 0, d.weekday);
      return {
        ...d,
        height: top ? (d.periods * 100) / top : 0,
        name: day.toLocaleDateString(locale, { weekday: 'short' }),
        today: day.toLocaleDateString('en-US', { weekday: 'short' }) === today,
      };
    });
  });

  protected readonly kpis = computed<Kpi[]>(() => {
    const data = this.data();
    const periods = this.periods() ?? [];
    const next = periods.find((p) => p.mark);
    const nextDue = data.homework?.[0];
    return data.stats.map((stat): Kpi => {
      const base = {
        key: stat.key,
        label: this.i18n.t(`app.dash.stat.${stat.key}`),
        value: this.num(stat.value),
      };
      switch (stat.key) {
        case 'my_periods_today':
          return {
            ...base,
            tone: 'academics',
            icon: 'calendar',
            note: next
              ? `${this.i18n.t(next.mark!)}: ${next.subject}`
              : periods.length
                ? this.i18n.t('app.dash.teach.over')
                : '',
            link: this.link('/timetable/my'),
          };
        case 'sections_unmarked':
          return {
            ...base,
            tone: stat.value ? 'alert' : 'people',
            icon: 'calendar',
            note: this.i18n.t(
              !data.working_day
                ? 'app.dash.teach.noSchool'
                : stat.value
                  ? 'app.dash.teach.waiting'
                  : 'app.dash.teach.done',
            ),
            link: this.link('/attendance'),
          };
        case 'my_homework':
          return {
            ...base,
            tone: 'communication',
            icon: 'book',
            note: nextDue
              ? this.i18n.t('app.dash.kid.nextDue', { date: this.date(nextDue.due) })
              : '',
            link: this.link('/homework'),
          };
        default: {
          const pupils = this.registers().reduce((sum, r) => sum + r.students, 0);
          return {
            ...base,
            tone: 'people',
            icon: 'users',
            note: pupils ? this.i18n.t('app.dash.teach.students', { count: this.num(pupils) }) : '',
            link: this.link('/students'),
          };
        }
      }
    });
  });

  private link(path: string): string | null {
    return this.can()(path) ? path : null;
  }

  protected num(value: number): string {
    return new Intl.NumberFormat(localeOf(this.i18n.lang())).format(value);
  }

  protected date(value: string): string {
    return formatDate(value, this.i18n.lang());
  }

  protected times(start: string, end: string): string {
    return `${start.slice(0, 5)} – ${end.slice(0, 5)}`;
  }
}
