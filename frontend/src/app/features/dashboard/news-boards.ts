import { ChangeDetectionStrategy, Component, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DashboardHoliday } from '../../core/api/dashboard.api';
import { Notice } from '../../core/api/notices.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';

/** Latest notices and coming holidays; the two cards join the grid around them. */
@Component({
  selector: 'sms-news-boards',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (notices(); as latest) {
      <section class="card board">
        <div class="board-head">
          <h3>{{ i18n.t('app.dash.latest') }}</h3>
          <a class="btn btn-ghost btn-sm btn-touch" routerLink="/notices">{{
            i18n.t('app.dash.viewAll')
          }}</a>
        </div>
        @if (latest.length) {
          <ul class="lines">
            @for (n of latest; track n.id) {
              <li>
                <a [routerLink]="['/notices', n.id]">{{ n.title }}</a>
                @if (!n.is_read) {
                  <span class="badge badge-success">{{ i18n.t('app.dash.new') }}</span>
                }
              </li>
            }
          </ul>
        } @else {
          <p class="empty">{{ i18n.t('app.dash.noNotices') }}</p>
        }
      </section>
    }
    @if (holidays(); as days) {
      <section class="card board">
        <h3>{{ i18n.t('app.dash.holidays') }}</h3>
        @if (days.length) {
          <ul class="lines">
            @for (h of days; track h.date + h.name) {
              <li>
                <span>{{ h.name }}</span>
                <span class="when">{{ date(h.date) }}</span>
              </li>
            }
          </ul>
        } @else {
          <p class="empty">{{ i18n.t('app.dash.noHolidays') }}</p>
        }
      </section>
    }
  `,
  styleUrls: ['./dashboard-boards.css'],
  styles: ':host { display: contents; }',
})
export class NewsBoards {
  protected readonly i18n = inject(I18n);

  readonly notices = input<Notice[] | null>(null);
  readonly holidays = input<DashboardHoliday[] | null>(null);

  protected date(value: string): string {
    return formatDate(value, this.i18n.lang());
  }
}
