import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  effect,
  inject,
  signal,
  untracked,
} from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Subscription, map } from 'rxjs';

import { AcademicsApi, Branch } from '../../core/api/academics.api';
import { apiErrorMessage } from '../../core/api/api-error';
import {
  DashboardApi,
  DashboardData,
  DashboardStat,
  TodayStatus,
  ViewablePerson,
} from '../../core/api/dashboard.api';
import { Notice, NoticesApi } from '../../core/api/notices.api';
import { SettingsService } from '../../core/api/settings.service';
import { Role } from '../../core/auth/auth.models';
import { AuthService } from '../../core/auth/auth.service';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, formatDateTime, localeOf } from '../../core/ui/dates';
import { Icon, IconName } from '../../core/ui/icon';
import { formatPaise } from '../../core/ui/money';
import { relativeDateText } from '../notices/notice-labels';
import {
  ACTIONS,
  ACTIVITY_LINKS,
  ATTENDANCE_STATS,
  CHILD_LINKS,
  LINK_FALLBACKS,
  PageLink,
  STAT_GROUPS,
  STAT_ICONS,
  STAT_LINKS,
  statGroup,
  canOpen,
} from './dashboard-links';

/** The server sends the classes with the lowest attendance first. */
const CLASS_LIMIT = 5;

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
  styleUrls: [
    './dashboard.css',
    './dashboard-fee-months.css',
    './dashboard-summary.css',
    './dashboard-theme.css',
  ],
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

  /** Set on `/overview/:role`: the page shows someone else's dashboard, read-only. */
  protected readonly view = toSignal(
    inject(ActivatedRoute).paramMap.pipe(map((params) => params.get('role') as Role | null)),
    { initialValue: null },
  );
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly academics = inject(AcademicsApi);
  /** The school's branches, loaded for the owner's branch switch. */
  protected readonly schoolBranches = signal<Branch[]>([]);
  /** The chosen branch is in the address, so "back" returns to it. */
  protected readonly branchId = toSignal(
    this.route.queryParamMap.pipe(map((q) => Number(q.get('branch')) || null)),
    { initialValue: null },
  );

  protected readonly people = signal<ViewablePerson[] | null>(null);
  protected readonly person = signal<number | null>(null);

  /** The branches those people belong to; a choice is offered only when there are several. */
  protected readonly branches = computed(() =>
    [...new Set((this.people() ?? []).map((p) => p.branch_name ?? ''))].sort((a, b) =>
      a.localeCompare(b),
    ),
  );
  /** Follows the chosen person, so there is one choice to keep, not two. */
  protected readonly branch = computed(
    () => (this.people() ?? []).find((p) => p.id === this.person())?.branch_name ?? '',
  );
  protected readonly branchPeople = computed(() =>
    (this.people() ?? []).filter((p) => (p.branch_name ?? '') === this.branch()),
  );

  /** Whose dashboard is on screen. */
  protected readonly role = computed<Role | undefined>(() => this.view() ?? this.auth.user()?.role);
  /** Notices are the signed-in user's own, so they stay off another person's dashboard. */
  protected readonly showNotices = computed(
    () => this.view() === null && !this.auth.hasRole('super_admin'),
  );
  private request?: Subscription;
  protected readonly latest = signal<Notice[] | null>(null);

  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly data = signal<DashboardData | null>(null);

  private readonly allStats = computed<StatView[]>(() =>
    (this.data()?.stats ?? []).map((stat) => this.statView(stat)),
  );
  protected readonly actions = computed(() => {
    // Shortcuts start work, so another person's dashboard has none.
    if (this.view() !== null) return [];
    const role = this.role();
    // Only roles that may post get the notice button; only office roles collect fees.
    const posts: Role[] = ['school_owner', 'management', 'headmaster', 'teacher'];
    const collects: Role[] = ['school_owner', 'management', 'accountant', 'clerk'];
    return ACTIONS.filter(
      (a) =>
        role !== undefined &&
        role !== 'parent' &&
        role !== 'student' &&
        (a.only === undefined || a.only === role) &&
        // An accountant does not take class attendance.
        (a.path !== '/attendance' || role !== 'accountant') &&
        (a.path !== '/notices' || posts.includes(role)) &&
        (a.path !== '/fees' || collects.includes(role)) &&
        this.can(a.path),
    );
  });
  /** The same action by the same person, several times in a row, is one line with a count. */
  protected readonly activity = computed(() => {
    const items = this.data()?.activity;
    if (!items) return null;
    const lines: ((typeof items)[number] & { count: number })[] = [];
    for (const item of items) {
      const last = lines.at(-1);
      if (last?.action === item.action && last.actor_name === item.actor_name) last.count++;
      else lines.push({ ...item, count: 1 });
    }
    return lines;
  });
  /** Today's lessons, with the one running now (or the next one) marked. */
  protected readonly periods = computed(() => {
    const periods = this.data()?.periods;
    if (!periods) return null;
    const now = new Date().toLocaleTimeString('en-GB', { timeZone: 'Asia/Kolkata' });
    const ahead = periods.findIndex((p) => p.end > now);
    return periods.map((p, i) => ({
      ...p,
      mark: i === ahead ? (p.start <= now ? 'app.dash.period.now' : 'app.dash.period.next') : null,
    }));
  });
  protected readonly classLimit = CLASS_LIMIT;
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
  /** Work waiting for this person. Counts of nothing are left out while anything else waits. */
  protected readonly attention = computed(() => {
    const all = this.data()?.attention ?? [];
    const waiting = all.filter((s) => s.value > 0);
    return (waiting.length ? waiting : all).map((s) => this.statView(s));
  });
  /** The remaining figures; the ring cards and waiting work have their own panels. */
  protected readonly stats = computed(() => {
    const shown = new Set((this.data()?.attention ?? []).map((s) => s.key));
    shown.add('attendance_today').add('staff_attendance_today');
    // A count of nothing to fix is not worth a card.
    if (!this.data()?.stats.some((s) => s.key === 'not_enrolled' && s.value > 0)) {
      if (this.role() !== 'clerk') shown.add('not_enrolled');
    }
    return this.allStats().filter((s) => !shown.has(s.key));
  });
  /** The figures sorted into one card per area, so like is read with like. */
  protected readonly statGroups = computed(() =>
    [
      ...STAT_GROUPS.map((key) => ({
        key: key as string,
        title: this.i18n.t(`app.nav.group.${key}`),
        stats: this.stats().filter((s) => statGroup(s.key) === key),
      })),
      { key: 'attention', title: this.i18n.t('app.dash.attention'), stats: this.attention() },
    ].filter((group) => group.stats.length > 0),
  );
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
  /** Fees received per month, as bars scaled to the best month. */
  protected readonly feeMonths = computed(() => {
    const months = this.data()?.fee_months ?? [];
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
  protected readonly hasFeeMonths = computed(() => this.feeMonths().some((m) => m.height > 0));
  protected readonly childLinks = computed<PageLink[]>(() =>
    CHILD_LINKS.filter((link) => this.can(link.path)),
  );

  constructor() {
    effect(() => {
      const view = this.view();
      this.branchId();
      untracked(() => this.open(view));
    });
    if (this.auth.hasRole('school_owner')) {
      this.academics
        .branches()
        .pipe(takeUntilDestroyed())
        .subscribe({ next: (list) => this.schoolBranches.set(list), error: () => undefined });
    }
  }

  protected retry(): void {
    this.open(this.view(), this.person());
  }

  protected chooseSchoolBranch(id: number | null): void {
    void this.router.navigate([], { relativeTo: this.route, queryParams: { branch: id } });
  }

  /** Opens the first person of the branch. */
  protected chooseBranch(name: string): void {
    const first = (this.people() ?? []).find((p) => (p.branch_name ?? '') === name);
    if (first && name !== this.branch()) this.choosePerson(first.id);
  }

  protected choosePerson(id: number): void {
    this.person.set(id);
    this.loadDashboard();
  }

  /** The own dashboard, or a lower role's: first the people, then the chosen one's figures. */
  private open(view: Role | null, keep: number | null = null): void {
    this.request?.unsubscribe();
    this.data.set(null);
    this.people.set(null);
    this.person.set(keep);
    this.latest.set(null);
    if (view === null) {
      this.loadDashboard();
      if (this.showNotices()) {
        this.noticesApi.list({ page_size: 3 }).subscribe({
          next: (page) => this.latest.set(page.items),
          error: () => this.latest.set([]),
        });
      }
      return;
    }
    this.loading.set(true);
    this.error.set(null);
    this.request = this.api
      .people(view)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (people) => {
          this.people.set(people);
          this.person.set(keep ?? people[0]?.id ?? null);
          if (this.person() === null) this.loading.set(false);
          else this.loadDashboard();
        },
        error: (err: unknown) => {
          this.error.set(apiErrorMessage(err));
          this.loading.set(false);
        },
      });
  }

  /** Whether the signed-in role may open this screen (role and module switch). */
  protected can(path: string): boolean {
    // Always the signed-in user's own rights, also on another person's dashboard.
    return canOpen(path, this.auth.user()?.role, (feature) => this.settings.isModuleOn(feature));
  }

  /** The address a card opens, or null when the viewer has no screen for it. */
  protected go(path: string | undefined, id?: number): string | null {
    if (path === undefined) return null;
    if (this.can(path)) return id === undefined ? path : `${path}/${id}`;
    const other = LINK_FALLBACKS[path];
    return other !== undefined && this.can(other) ? other : null;
  }

  protected activityPath(action: string): string | undefined {
    return ACTIVITY_LINKS[action.split('.')[0]];
  }

  /** "09:00 – 09:40" */
  protected times(start: string, end: string): string {
    return `${start.slice(0, 5)} – ${end.slice(0, 5)}`;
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

  protected dateTime(value: string): string {
    return formatDateTime(value, this.i18n.lang());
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
    this.request?.unsubscribe();
    const view = this.view();
    const userId = this.person();
    this.request = this.api
      .get(
        view !== null && userId !== null ? { role: view, userId } : undefined,
        this.auth.hasRole('school_owner') ? (this.branchId() ?? undefined) : undefined,
      )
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
    const link = this.go(STAT_LINKS[stat.key]);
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
