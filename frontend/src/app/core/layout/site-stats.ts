import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';

import { SiteService } from '../api/site.service';
import { I18n } from '../i18n/i18n';
import { Icon } from '../ui/icon';

/**
 * Platform totals for visitors, as two tilted cards with a small student chart.
 * Renders nothing when the platform admin turns the totals off.
 */
@Component({
  selector: 'sms-site-stats',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (view(); as v) {
      <div class="main-card">
        <span class="bubble top" aria-hidden="true"><sms-icon name="chart" [size]="20" /></span>
        <p class="title">{{ i18n.t('app.stats.students') }}</p>
        <p class="badge-line">{{ i18n.t('app.stats.joined', { count: v.joined }) }}</p>
        <p class="big">{{ v.students }}</p>
        <div class="columns" role="img" [attr.aria-label]="v.summary">
          @for (bar of v.bars; track bar.key) {
            <span class="column" [title]="bar.label" [style.height.%]="bar.height"></span>
          }
        </div>
      </div>

      <div class="side-card">
        <div class="side-head">
          <span class="chip" aria-hidden="true"><sms-icon name="users" [size]="18" /></span>
          <span class="active">{{ i18n.t('app.stats.active') }}</span>
        </div>
        <dl>
          @for (item of v.items; track item.key) {
            <div>
              <dt>{{ i18n.t(item.key) }}</dt>
              <dd>{{ item.value }}</dd>
            </div>
          }
        </dl>
      </div>
    }
  `,
  styles: `
    :host {
      display: block;
      color: var(--text);
      text-align: left;
    }

    p,
    dl,
    dd {
      margin: 0;
    }

    .main-card,
    .side-card {
      position: relative;
      background: var(--surface);
      border-radius: var(--radius-lg);
      box-shadow: var(--shadow-float);
    }

    .main-card {
      width: 88%;
      padding: var(--space-3) var(--space-4);
      transform: rotate(-4deg);
    }

    .side-card {
      z-index: 1;
      width: 66%;
      margin: calc(-1 * var(--space-1)) 0 0 auto;
      padding: var(--space-3);
      transform: rotate(5deg);
    }

    .title {
      font-size: 0.72rem;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-align: center;
      text-transform: uppercase;
      color: var(--muted);
    }

    .badge-line,
    .active {
      font-size: 0.72rem;
      font-weight: 700;
      color: var(--success);
      background: var(--success-bg);
      border-radius: 999px;
    }

    .badge-line {
      margin-top: var(--space-1);
      padding: 2px var(--space-3);
    }

    .active {
      padding: 2px var(--space-2);
    }

    .big {
      font-family: var(--font-display);
      font-size: 1.9rem;
      font-weight: 800;
      line-height: 1.3;
      letter-spacing: -0.02em;
    }

    .columns {
      display: flex;
      align-items: flex-end;
      gap: var(--space-1);
      height: 52px;
    }

    .column {
      flex: 1;
      min-height: 3px;
      background: var(--green);
      border-radius: 999px;
      opacity: 0.3;
    }

    .column:last-child {
      opacity: 1;
    }

    .bubble {
      position: absolute;
      display: grid;
      place-items: center;
      width: 44px;
      height: 44px;
      color: var(--art-red);
      background: var(--surface);
      border-radius: 50%;
      box-shadow: var(--shadow-float);
    }

    .top {
      top: calc(-1 * var(--space-4));
      right: calc(-1 * var(--space-4));
    }

    /* Side by side, for places that are wide but not tall. */
    :host(.wide-row) {
      display: flex;
      align-items: flex-end;
      gap: var(--space-3);
      max-width: 27rem;
    }

    :host(.wide-row) .main-card {
      flex: 4 1 0;
      width: auto;
      min-width: 0;
    }

    :host(.wide-row) .side-card {
      flex: 3 1 0;
      width: auto;
      min-width: 0;
      margin: 0;
    }

    :host(.wide-row) .columns {
      height: 32px;
    }

    .side-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    .chip {
      display: grid;
      place-items: center;
      width: 32px;
      height: 32px;
      color: var(--tone-green-fg);
      background: var(--tone-green-bg);
      border-radius: var(--radius-sm);
    }

    dl {
      display: flex;
      gap: var(--space-4);
      margin-top: var(--space-2);
    }

    dl div {
      display: flex;
      flex-direction: column-reverse;
    }

    dt {
      font-size: 0.72rem;
      color: var(--muted);
    }

    dd {
      font-family: var(--font-display);
      font-size: 1.25rem;
      font-weight: 800;
    }
  `,
})
export class SiteStats {
  private readonly site = inject(SiteService);
  protected readonly i18n = inject(I18n);

  protected readonly view = computed(() => {
    const stats = this.site.notices()?.stats;
    if (!stats) return null;
    const locale = this.i18n.lang() === 'mr' ? 'mr-IN' : 'en-IN';
    const number = new Intl.NumberFormat(locale);
    const month = new Intl.DateTimeFormat(locale, { month: 'long', year: 'numeric' });
    const top = Math.max(1, ...stats.growth.map((g) => g.students));
    const bars = stats.growth.map((g) => ({
      key: g.month,
      label: `${month.format(new Date(`${g.month}-01T00:00:00`))}: ${number.format(g.students)}`,
      height: (g.students / top) * 100,
    }));
    return {
      students: number.format(stats.students),
      // Current students who joined after the first month shown.
      joined: number.format(stats.students - (stats.growth[0]?.students ?? 0)),
      bars,
      summary: bars.map((b) => b.label).join(', '),
      items: (['schools', 'branches'] as const).map((name) => ({
        key: `app.stats.${name}${stats[name] === 1 ? '.one' : ''}`,
        value: number.format(stats[name]),
      })),
    };
  });

  constructor() {
    this.site.load();
  }
}
