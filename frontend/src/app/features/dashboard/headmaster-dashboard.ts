import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DashboardData, DashboardLeave } from '../../core/api/dashboard.api';
import { Notice } from '../../core/api/notices.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, localeOf } from '../../core/ui/dates';
import { STAT_LINKS } from './dashboard-links';
import { Kpi, KpiCards } from './kpi-cards';
import { NewsBoards } from './news-boards';

/** A headmaster's home: who is in today, what waits for a decision and how attendance runs. */
@Component({
  selector: 'sms-headmaster-dashboard',
  imports: [KpiCards, NewsBoards, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './headmaster-dashboard.html',
  styleUrls: [
    './dashboard-boards.css',
    './dashboard-charts.css',
    './staff-boards.css',
    './headmaster-dashboard.css',
  ],
})
export class HeadmasterDashboard {
  protected readonly i18n = inject(I18n);

  readonly data = input.required<DashboardData>();
  readonly notices = input<Notice[] | null>(null);
  /** Whether the viewer may open a screen. */
  readonly can = input.required<(path: string) => boolean>();

  /** Sections still to be marked come first, then the lowest attendance. */
  protected readonly registers = computed(() =>
    (this.data().registers ?? [])
      .map((r) => ({ ...r, percent: r.marked ? Math.round((r.present * 100) / r.marked) : 0 }))
      .sort((a, b) => Number(!!a.marked) - Number(!!b.marked) || a.percent - b.percent),
  );

  protected readonly trend = computed(() =>
    (this.data().attendance_trend ?? []).map((day) => {
      const percent = day.marked ? Math.round((day.present * 100) / day.marked) : 0;
      const date = new Date(`${day.date}T00:00:00`);
      return {
        date: day.date,
        percent,
        short: date.toLocaleDateString(localeOf(this.i18n.lang()), { day: 'numeric' }),
        label: this.i18n.t('app.dash.trendDay', {
          date: this.date(day.date),
          percent: this.num(percent),
          present: this.num(day.present),
          marked: this.num(day.marked),
        }),
      };
    }),
  );

  protected readonly staffMarked = computed(
    () => !!this.data().stats.find((s) => s.key === 'staff_attendance_today')?.total,
  );

  /** The head counts, as a short list of screens. */
  protected readonly glance = computed(() =>
    ['students', 'teachers', 'staff', 'classes', 'sections', 'not_enrolled', 'open_admissions']
      .map((key) => this.data().stats.find((s) => s.key === key))
      .filter((s) => s !== undefined),
  );

  protected readonly kpis = computed<Kpi[]>(() => {
    const data = this.data();
    const stat = (key: string) => data.stats.find((s) => s.key === key);
    const cards: Kpi[] = [];
    const presence = (key: string, tone: Kpi['tone'], icon: Kpi['icon']) => {
      const s = stat(key);
      if (!s) return;
      const marked = s.total ?? 0;
      cards.push({
        key,
        tone,
        icon,
        label: this.i18n.t(`app.dash.stat.${key}`),
        value: marked ? `${this.num(Math.round((s.value * 100) / marked))}%` : '—',
        note: marked
          ? this.i18n.t('app.dash.teach.presentOf', {
              present: this.num(s.value),
              total: this.num(marked),
            })
          : this.i18n.t('app.dash.notMarkedYet'),
        link: this.link('/attendance'),
      });
    };
    presence('attendance_today', 'people', 'users');
    presence('staff_attendance_today', 'academics', 'idcard');
    const unmarked = stat('sections_unmarked');
    if (unmarked) {
      cards.push({
        key: unmarked.key,
        tone: unmarked.value ? 'alert' : 'finance',
        icon: 'calendar',
        label: this.i18n.t(`app.dash.stat.${unmarked.key}`),
        value: this.num(unmarked.value),
        note: this.i18n.t(
          !data.working_day
            ? 'app.dash.teach.noSchool'
            : unmarked.value
              ? 'app.dash.head.follow'
              : 'app.dash.teach.done',
        ),
        link: this.link('/attendance'),
      });
    }
    const leave = stat('pending_leave');
    if (leave) {
      cards.push({
        key: leave.key,
        tone: leave.value ? 'alert' : 'communication',
        icon: 'history',
        label: this.i18n.t(`app.dash.stat.${leave.key}`),
        value: this.num(leave.value),
        note: this.i18n.t(leave.value ? 'app.dash.head.decide' : 'app.dash.office.noneWaiting'),
        link: this.link('/staff/leave'),
      });
    }
    return cards;
  });

  protected statPath(key: string): string | null {
    return this.link(STAT_LINKS[key] ?? '');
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

  protected days(leave: DashboardLeave): string {
    const from = this.date(leave.from_date);
    if (leave.half_day) return `${from} · ${this.i18n.t('app.dash.head.halfDay')}`;
    return leave.from_date === leave.to_date ? from : `${from} – ${this.date(leave.to_date)}`;
  }
}
