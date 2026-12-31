import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Icon, IconName } from '../../core/ui/icon';

export interface Kpi {
  key: string;
  /** Picks the colour. `alert` is for work that is waiting. */
  tone: 'people' | 'finance' | 'academics' | 'communication' | 'alert';
  icon: IconName;
  label: string;
  value: string;
  note: string;
  /** Null when the viewer has no screen for it. */
  link: string | null;
}

/** A row of count cards; a whole card opens its screen. */
@Component({
  selector: 'sms-kpi-cards',
  imports: [Icon, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <ul class="kpis">
      @for (k of items(); track k.key) {
        <li [class]="'card kpi is-' + k.tone" [attr.data-key]="k.key">
          @if (k.link; as link) {
            <a class="kpi-open" [routerLink]="link" [attr.aria-label]="k.label"></a>
          }
          <span class="kpi-icon"><sms-icon [name]="k.icon" [size]="18" /></span>
          <span class="kpi-label">{{ k.label }}</span>
          <strong>{{ k.value }}</strong>
          <span class="kpi-note">{{ k.note }}</span>
        </li>
      }
    </ul>
  `,
  styleUrls: ['./dashboard-boards.css', './kpi-cards.css'],
})
export class KpiCards {
  readonly items = input.required<Kpi[]>();
}
