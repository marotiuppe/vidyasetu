import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  input,
  linkedSignal,
  signal,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { DashboardChild } from '../../core/api/dashboard.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, localeOf } from '../../core/ui/dates';

type Attendance = NonNullable<DashboardChild['attendance']>;
type Day = Attendance['days'][number];

const STATUSES = ['present', 'absent', 'leave'] as const;

/** A child's attendance: a month calendar, with the month's and the year's figures beside it. */
@Component({
  selector: 'sms-family-attendance',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './family-attendance.html',
  styleUrl: './family-attendance.css',
  host: {
    '(document:click)': 'pin(null)',
    '(document:keydown.escape)': 'close()',
  },
})
export class FamilyAttendance {
  private readonly i18n = inject(I18n);

  readonly attendance = input.required<Attendance>();
  /** Whether the viewer may open the attendance screen. */
  readonly open = input(false);

  protected readonly t = this.i18n.t;

  private readonly today = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });

  /** Months with something to show, plus the running one; "2026-12". */
  private readonly months = computed(() => {
    const months = new Set(this.attendance().months.map((m) => m.month));
    months.add(this.today.slice(0, 7));
    return [...months].sort();
  });
  protected readonly month = linkedSignal(() => this.months().at(-1) ?? this.today.slice(0, 7));
  private readonly at = computed(() => this.months().indexOf(this.month()));
  protected readonly hasEarlier = computed(() => this.at() > 0);
  protected readonly hasLater = computed(() => this.at() < this.months().length - 1);

  private readonly byDate = computed(() => new Map(this.attendance().days.map((d) => [d.date, d])));

  protected readonly title = computed(() =>
    new Date(`${this.month()}-01T00:00:00`).toLocaleDateString(localeOf(this.i18n.lang()), {
      month: 'long',
      year: 'numeric',
    }),
  );
  /** Sunday first; 4 January 2026 was a Sunday. */
  protected readonly weekdays = computed(() =>
    Array.from({ length: 7 }, (_, i) =>
      new Date(2026, 0, 4 + i).toLocaleDateString(localeOf(this.i18n.lang()), { weekday: 'short' }),
    ),
  );
  /** Blank cells up to the first day, then one cell for each day of the month. */
  protected readonly cells = computed(() => {
    const [year, month] = this.month().split('-').map(Number);
    const blanks = new Date(year, month - 1, 1).getDay();
    const length = new Date(year, month, 0).getDate();
    const days = Array.from({ length }, (_, i) => {
      const date = `${this.month()}-${String(i + 1).padStart(2, '0')}`;
      const mark = this.byDate().get(date) ?? null;
      return {
        key: date,
        number: i + 1,
        date,
        mark,
        column: (blanks + i) % 7,
        row: Math.floor((blanks + i) / 7),
        today: date === this.today,
        label: `${formatDate(date, this.i18n.lang())}: ${this.statusText(mark)}`,
      };
    });
    const empty = Array.from({ length: blanks }, (_, i) => ({ key: `blank-${i}`, date: null }));
    return [...empty, ...days];
  });

  /** This month's counts and share present. */
  protected readonly summary = computed(() => {
    const days = this.attendance().days.filter((d) => d.date.startsWith(this.month()));
    const counts = STATUSES.map((status) => ({
      status,
      count: days.filter((d) => d.status === status).length,
    }));
    return {
      counts,
      percent: days.length ? Math.round((counts[0].count * 100) / days.length) : null,
    };
  });
  /** A clicked day stays shown; hovering or focusing another one previews it. */
  private readonly pinned = signal<string | null>(null);
  private readonly hovered = signal<string | null>(null);
  protected readonly selected = computed(() => this.hovered() ?? this.pinned());
  protected step(by: number): void {
    const next = this.months()[this.at() + by];
    if (next) this.month.set(next);
  }

  protected preview(date: string | null): void {
    this.hovered.set(date);
  }

  /** Keeps a day's card open; a click anywhere else closes it. */
  protected pin(date: string | null, event?: Event): void {
    event?.stopPropagation();
    this.pinned.set(date);
  }

  protected close(): void {
    this.pinned.set(null);
    this.hovered.set(null);
  }

  protected statusText(day: Day | null): string {
    return this.t(`app.dash.status.${day?.status ?? 'notMarked'}`);
  }

  protected letter(status: string): string {
    return this.t(`app.dash.mark.${status}`);
  }

  protected date(value: string): string {
    return formatDate(value, this.i18n.lang());
  }
}
