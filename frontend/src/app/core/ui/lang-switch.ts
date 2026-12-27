import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { I18n } from '../i18n/i18n';

/** English / Marathi switch for the screens seen before sign-in. */
@Component({
  selector: 'sms-lang-switch',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <button
      type="button"
      class="btn btn-ghost btn-sm"
      [attr.lang]="i18n.lang() === 'en' ? 'mr' : 'en'"
      (click)="i18n.choose(i18n.lang() === 'en' ? 'mr' : 'en')"
    >
      {{ i18n.lang() === 'en' ? 'मराठी' : 'English' }}
    </button>
  `,
})
export class LangSwitch {
  protected readonly i18n = inject(I18n);
}
