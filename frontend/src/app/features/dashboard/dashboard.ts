import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  signal,
} from '@angular/core';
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
import { SchoolService } from '../../core/api/school.service';
import { SettingsService } from '../../core/api/settings.service';
import { Role } from '../../core/auth/auth.models';
import { AuthService } from '../../core/auth/auth.service';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, localeOf } from '../../core/ui/dates';
import { Icon, IconName } from '../../core/ui/icon';
import { formatPaise } from '../../core/ui/money';
import { relativeDateText } from '../notices/notice-labels';
import {
  ATTENDANCE_STATS,
  CHILD_LINKS,
  PageLink,
  QUICK_LINKS,
  STAT_ICONS,
  STAT_LINKS,
  canOpen,
} from './dashboard-links';

type Tone = 'green' | 'lavender' | 'peach' | 'sky';
const TONES: Tone[] = ['green', 'lavender', 'peach', 'sky'];

/** One stat card, ready to show. `link` is null when the role cannot open that screen. */
interface StatView {
  key: string;
  label: string;
  value: string;
  note: string | null;
  icon: IconName;
  tone: Tone;
  link: string | null;
}

@Component({
  selector: 'sms-dashboard',
  imports: [Icon, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.css',
})
export class Dashboard {
  private readonly auth = inject(AuthService);
  private readonly api = inject(DashboardApi);
  private readonly destroyRef = inject(DestroyRef);
  private readonly settings = inject(SettingsService);
  private readonly school = inject(SchoolService);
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

  protected readonly yearName = this.school.year;
  protected readonly schoolName = computed(
    () => this.school.name() ?? this.i18n.t('app.shell.portal'),
  );

  protected readonly role = computed<Role | undefined>(() => this.auth.user()?.role);
  protected readonly showNotices = !this.auth.hasRole('super_admin');
  protected readonly latest = signal<Notice[] | null>(null);

  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly data = signal<DashboardData | null>(null);

  protected readonly stats = computed<StatView[]>(() =>
    (this.data()?.stats ?? []).map((stat, index) => this.statView(stat, index)),
  );
  protected readonly quickLinks = computed<PageLink[]>(() => {
    const role = this.role();
    const links = role === undefined ? [] : (QUICK_LINKS[role] ?? []);
    return links.filter((link) => this.can(link.path));
  });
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

  private statView(stat: DashboardStat, index: number): StatView {
    const labelKey = `app.dash.stat.${stat.key}`;
    const translated = this.i18n.t(labelKey);
    const label = translated === labelKey ? stat.key.replace(/_/g, ' ') : translated;
    const path = STAT_LINKS[stat.key];
    const link = path !== undefined && this.can(path) ? path : null;
    const icon = STAT_ICONS[stat.key] ?? 'dashboard';
    const tone = TONES[index % TONES.length];

    if (ATTENDANCE_STATS.has(stat.key) && stat.total === 0) {
      return {
        key: stat.key,
        label,
        value: '—',
        note: this.i18n.t('app.dash.notMarkedYet'),
        icon,
        tone,
        link,
      };
    }
    if (stat.key.endsWith('_paise')) {
      return { key: stat.key, label, value: formatPaise(stat.value), note: null, icon, tone, link };
    }
    const value =
      stat.total === null
        ? this.num(stat.value)
        : `${this.num(stat.value)} / ${this.num(stat.total)}`;
    return { key: stat.key, label, value, note: null, icon, tone, link };
  }
}
