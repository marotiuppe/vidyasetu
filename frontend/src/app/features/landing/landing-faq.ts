import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { I18n } from '../../core/i18n/i18n';
import { Icon } from '../../core/ui/icon';

const SAFETY = ['own', 'roles', 'signin', 'log'];
const QUESTIONS = ['phone', 'language', 'branches', 'import', 'pay', 'internet'];

/** How student data is protected, and the questions schools ask first. */
@Component({
  selector: 'sms-landing-faq',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './landing-faq.html',
  styleUrl: './landing-faq.css',
})
export class LandingFaq {
  protected readonly i18n = inject(I18n);
  protected readonly safety = SAFETY;
  protected readonly questions = QUESTIONS;
}
