import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  signal,
} from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { apiErrorMessage } from '../../core/api/api-error';
import {
  DashboardApi,
  DashboardData,
  DashboardStat,
  TodayStatus,
} from '../../core/api/dashboard.api';
import { Notice, NoticesApi } from '../../core/api/notices.api';
import { SettingsService } from '../../core/api/settings.service';
import { Role } from '../../core/auth/auth.models';
import { AuthService } from '../../core/auth/auth.service';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, localeOf } from '../../core/ui/dates';
import { Icon, IconName } from '../../core/ui/icon';
import { formatPaise } from '../../core/ui/money';
import { relativeDateText } from '../notices/notice-labels';
import {
  ACTIONS,
  ATTENDANCE_STATS,
  CHILD_LINKS,
  PageLink,
  STAT_ICONS,
  STAT_LINKS,
  canOpen,
} from './dashboard-links';

/** One figure of the summary strip, ready to show. `link` is null when the role cannot open that screen. */
interface StatView {
  key: string;
  label: string;
  value: string;
  note: string | null;
  icon: IconName;
  link: string | null;
}

/** One large card with a ring. `percent` is null while there is nothing to measure yet. */
interface RingCard {
  key: 'students' | 'staff' | 'fees';
  title: string;
  percent: number | null;
  facts: { label: string; value: string }[];
  link: string | null;
  linkLabel: string;
}

@Component({
  selector: 'sms-dashboard',
  imports: [Icon, NgTemplateOutlet, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.css',
})
export class Dashboard {
  private readonly auth = inject(AuthService);
  private readonly api = inject(DashboardApi);
  private readonly destroyRef = inject(DestroyRef);
  private readonly settings = inject(SettingsService);
  private readonly noticesApi = inject(NoticesApi);
  protected readonly i18n = inject(I18n);

  protected readonly firstName = computed(() => this.auth.user()?.full_name.split(' ')[0] ?? '');
  protected readonly today = computed(() =>
    new Date().toLocaleDateString(localeOf(this.i18n.lang()), {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    }),
  );

  protected readonly role = computed<Role | undefined>(() => this.auth.user()?.role);
  protected readonly showNotices = !this.auth.hasRole('super_admin');
  protected readonly latest = signal<Notice[] | null>(null);

  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly data = signal<DashboardData | null>(null);

  private readonly allStats = computed<StatView[]>(() =>
    (this.data()?.stats ?? []).map((stat) => this.statView(stat)),
  );
  protected readonly actions = computed(() => {
    const role = this.role();
    // Only roles that may post get the notice button; only office roles collect fees.
    const posts: Role[] = ['school_owner', 'management', 'headmaster', 'teacher'];
    const collects: Role[] = ['school_owner', 'management', 'accountant', 'clerk'];
    return ACTIONS.filter(
      (a) =>
        role !== undefined &&
        role !== 'parent' &&
        role !== 'student' &&
        (a.path !== '/notices' || posts.includes(role)) &&
        (a.path !== '/fees' || collects.includes(role)) &&
        this.can(a.path),
    );
  });
  protected readonly classes = computed(() =>
    (this.data()?.class_attendance ?? []).map((c) => ({
      ...c,
      percent: Math.round((c.present * 100) / c.marked),
    })),
  );
  /** The large cards that lead the page: attendance today and the year's fees. */
  protected readonly rings = computed<RingCard[]>(() => {
    const data = this.data();
    const cards: RingCard[] = [];
    const attendance = (key: 'students' | 'staff', statKey: string, titleKey: string) => {
      const stat = data?.stats.find((s) => s.key === statKey);
      if (!stat) return;
      const marked = stat.total ?? 0;
      cards.push({
        key,
        title: this.i18n.t(titleKey),
        percent: marked ? Math.round((stat.value * 100) / marked) : null,
        facts: marked
          ? [
              { label: this.i18n.t('app.dash.status.present'), value: this.num(stat.value) },
              { label: this.i18n.t('app.dash.notPresent'), value: this.num(marked - stat.value) },
            ]
          : [],
        link: this.can('/attendance') ? '/attendance' : null,
        linkLabel: this.i18n.t('app.nav.attendance'),
      });
    };
    attendance('students', 'attendance_today', 'app.dash.today');
    attendance('staff', 'staff_attendance_today', 'app.dash.staffToday');
    const fees = data?.fee_summary;
    if (fees && fees.billed_paise > 0) {
      cards.push({
        key: 'fees',
        title: this.i18n.t('app.dash.feesYear'),
        percent: Math.round((fees.collected_paise * 100) / fees.billed_paise),
        facts: [
          { label: this.i18n.t('app.dash.collected'), value: formatPaise(fees.collected_paise) },
          { label: this.i18n.t('app.dash.overdue'), value: formatPaise(fees.overdue_paise) },
        ],
        link: this.can('/fees') ? '/fees' : null,
        linkLabel: this.i18n.t('app.nav.fees'),
      });
    }
    return cards;
  });
  /** Work waiting today, only what is above zero. */
  protected readonly attention = computed(() =>
    (this.data()?.attention ?? []).filter((s) => s.value > 0).map((s) => this.statView(s)),
  );
  /** The remaining figures; the ring cards and waiting work have their own panels. */
  protected readonly stats = computed(() => {
    const shown = new Set((this.data()?.attention ?? []).map((s) => s.key));
    shown.add('attendance_today').add('staff_attendance_today');
    return this.allStats().filter((s) => !shown.has(s.key));
  });
  /** Points of the trend line in a 100 x 100 box. */
  protected readonly line = computed(() => {
    const days = this.trend();
    const points = days.map((d, i) => ({
      ...d,
      x: ((i + 0.5) * 100) / days.length,
      y: 100 - d.percent,
    }));
    const path = points.map((p, i) => `${i ? 'L' : 'M'}${p.x} ${p.y}`).join(' ');
    const area = points.length
      ? `${path} L${points[points.length - 1].x} 100 L${points[0].x} 100 Z`
      : '';
    return { points, path, area };
  });
  protected readonly trend = computed(() =>
    (this.data()?.attendance_trend ?? []).map((day) => {
      const percent = day.marked ? Math.round((day.present * 100) / day.marked) : 0;
      return {
        date: day.date,
        percent,
        short: new Date(`${day.date}T00:00:00`).toLocaleDateString(localeOf(this.i18n.lang()), {
          day: 'numeric',
        }),
        label: this.i18n.t('app.dash.trendDay', {
          date: formatDate(day.date, this.i18n.lang()),
          percent: this.num(percent),
          present: this.num(day.present),
          marked: this.num(day.marked),
        }),
      };
    }),
  );
  protected readonly childLinks = computed<PageLink[]>(() =>
    CHILD_LINKS.filter((link) => this.can(link.path)),
  );

  constructor() {
    this.loadDashboard();
    if (this.showNotices) {
      this.noticesApi.list({ page_size: 3 }).subscribe({
        next: (page) => this.latest.set(page.items),
        error: () => this.latest.set([]),
      });
    }
  }

  protected retry(): void {
    this.loadDashboard();
  }

  /** Whether the signed-in role may open this screen (role and module switch). */
  protected can(path: string): boolean {
    return canOpen(path, this.role(), (feature) => this.settings.isModuleOn(feature));
  }

  protected relativeDate(value: string): string {
    return relativeDateText(value, this.i18n.t, this.i18n.lang());
  }

  protected num(value: number, maxFractionDigits = 0): string {
    return new Intl.NumberFormat(localeOf(this.i18n.lang()), {
      maximumFractionDigits: maxFractionDigits,
    }).format(value);
  }

  protected money(paise: number): string {
    return formatPaise(paise);
  }

  protected date(value: string): string {
    return formatDate(value, this.i18n.lang());
  }

  protected percent(value: number | null): string {
    return value === null ? '—' : `${this.num(value, 1)}%`;
  }

  protected statusText(status: TodayStatus | null): string {
    return this.i18n.t(`app.dash.status.${status ?? 'notMarked'}`);
  }

  protected statusBadge(status: TodayStatus | null): string {
    switch (status) {
      case 'present':
        return 'badge badge-success';
      case 'absent':
        return 'badge badge-danger';
      case 'leave':
        return 'badge badge-warn';
      default:
        return 'badge badge-muted';
    }
  }

  private loadDashboard(): void {
    this.loading.set(true);
    this.error.set(null);
    this.api
      .get()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (data) => {
          this.data.set(data);
          this.loading.set(false);
        },
        error: (err: unknown) => {
          this.error.set(apiErrorMessage(err));
          this.loading.set(false);
        },
      });
  }

  private statView(stat: DashboardStat): StatView {
    const labelKey = `app.dash.stat.${stat.key}`;
    const translated = this.i18n.t(labelKey);
    const label = translated === labelKey ? stat.key.replace(/_/g, ' ') : translated;
    const path = STAT_LINKS[stat.key];
    const link = path !== undefined && this.can(path) ? path : null;
    const icon = STAT_ICONS[stat.key] ?? 'dashboard';

    if (ATTENDANCE_STATS.has(stat.key) && stat.total === 0) {
      return {
        key: stat.key,
        label,
        value: '—',
        note: this.i18n.t('app.dash.notMarkedYet'),
        icon,
        link,
      };
    }
    if (stat.key.endsWith('_paise')) {
      return { key: stat.key, label, value: formatPaise(stat.value), note: null, icon, link };
    }
    const value =
      stat.total === null
        ? this.num(stat.value)
        : `${this.num(stat.value)} / ${this.num(stat.total)}`;
    return { key: stat.key, label, value, note: null, icon, link };
  }
}
