import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { Icon, IconName } from '../../core/ui/icon';
import { Zoom } from './viewer';
import { scrollToId } from './scroll';
import { I18n } from '../../core/i18n/i18n';

const BENEFITS = ['access', 'remote', 'backup', 'tracking'];
const GALLERY = ['parent', 'teacher', 'students', 'fees', 'headmaster', 'attendance', 'notices'];
const ROLES: { key: string; icon: IconName }[] = [
  { key: 'teacher', icon: 'user' },
  { key: 'office', icon: 'building' },
  { key: 'parent', icon: 'users' },
];

/** Benefits, the screenshot gallery and what each kind of user gets. */
@Component({
  selector: 'sms-landing-cta',
  imports: [Icon, Zoom],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './landing-cta.html',
  styleUrl: './landing-cta.css',
})
export class LandingCta {
  protected readonly i18n = inject(I18n);
  protected readonly benefits = BENEFITS;
  protected readonly gallery = [...GALLERY, ...GALLERY];
  protected readonly roles = ROLES;

  protected goTo(event: Event, id: string): void {
    scrollToId(event, id);
  }
}
