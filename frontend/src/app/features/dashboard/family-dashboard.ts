import { ChangeDetectionStrategy, Component, computed, inject, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DashboardData, TodayStatus } from '../../core/api/dashboard.api';
import { Notice } from '../../core/api/notices.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, localeOf } from '../../core/ui/dates';
import { Icon } from '../../core/ui/icon';
import { formatPaise } from '../../core/ui/money';
import { PageLink } from './dashboard-links';
import { FamilyAttendance } from './family-attendance';
import { markCurrent } from './lessons';

/** The home page of a parent or student: one child at a time, as counts, charts and lists. */
@Component({
  selector: 'sms-family-dashboard',
  imports: [FamilyAttendance, Icon, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './family-dashboard.html',
  styleUrls: ['./dashboard-boards.css', './dashboard-charts.css'],
})
export class FamilyDashboard {
  protected readonly i18n = inject(I18n);

  readonly data = input.required<DashboardData>();
  /** Latest notices of the signed-in user; null on another person's dashboard. */
  readonly notices = input<Notice[] | null>(null);
  /** The screens the viewer may open. */
  readonly links = input<PageLink[]>([]);

  private readonly chosen = signal<number | null>(null);
  protected readonly kids = computed(() => this.data().children ?? []);
  protected readonly kid = computed(
    () => this.kids().find((k) => k.student_id === this.chosen()) ?? this.kids()[0],
  );

  protected readonly lessons = computed(() => {
    const lessons = this.kid()?.lessons;
    return lessons ? markCurrent(lessons) : null;
  });
  protected readonly homework = computed(() => {
    const kid = this.kid();
    // Homework is listed by class and section, the way the child's own label reads.
    return (this.data().homework ?? []).filter((h) => h.section === kid?.class_label);
  });
  protected readonly overdue = computed(() => {
    const due = this.kid()?.fees_due_date;
    const day = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
    return !!due && due < day;
  });

  protected readonly paidShare = computed(() => {
    const fees = this.kid()?.fees;
    return fees && fees.billed_paise > 0
      ? Math.round((fees.paid_paise * 100) / fees.billed_paise)
      : null;
  });

  protected choose(id: number): void {
    this.chosen.set(id);
  }

  protected can(path: string): boolean {
    return this.links().some((l) => l.path === path);
  }

  protected initials(name: string): string {
    return name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join('');
  }

  protected num(value: number, digits = 0): string {
    return new Intl.NumberFormat(localeOf(this.i18n.lang()), {
      maximumFractionDigits: digits,
    }).format(value);
  }

  protected money(paise: number): string {
    return formatPaise(paise);
  }

  protected date(value: string): string {
    return formatDate(value, this.i18n.lang());
  }

  protected times(start: string, end: string): string {
    return `${start.slice(0, 5)} – ${end.slice(0, 5)}`;
  }

  protected statusText(status: TodayStatus | null): string {
    return this.i18n.t(`app.dash.status.${status ?? 'notMarked'}`);
  }

  protected statusBadge(status: TodayStatus | null): string {
    const tone = { present: 'success', absent: 'danger', leave: 'warn' } as const;
    return `badge badge-${status ? tone[status] : 'muted'}`;
  }
}
