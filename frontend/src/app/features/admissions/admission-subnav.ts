import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';

import { I18n } from '../../core/i18n/i18n';

/** Links between the three Admissions pages: applications, enquiry calls and chat answers. */
@Component({
  selector: 'sms-admission-subnav',
  imports: [RouterLink, RouterLinkActive],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <nav class="subnav" [attr.aria-label]="i18n.t('assistant.subnav.label')">
      <a
        routerLink="/admissions"
        routerLinkActive="is-current"
        ariaCurrentWhenActive="page"
        [routerLinkActiveOptions]="{ exact: true }"
        >{{ i18n.t('assistant.subnav.applications') }}</a
      >
      <a
        routerLink="/admissions/leads"
        routerLinkActive="is-current"
        ariaCurrentWhenActive="page"
        >{{ i18n.t('assistant.subnav.leads') }}</a
      >
      <a
        routerLink="/admissions/faqs"
        routerLinkActive="is-current"
        ariaCurrentWhenActive="page"
        >{{ i18n.t('assistant.subnav.faqs') }}</a
      >
    </nav>
  `,
  styles: `
    .subnav {
      display: flex;
      flex-wrap: wrap;
      gap: var(--space-2);
      margin-bottom: var(--space-4);
    }

    .subnav a {
      display: inline-flex;
      align-items: center;
      min-height: 44px;
      padding: 0 var(--space-4);
      font-size: 0.875rem;
      font-weight: 600;
      color: var(--text);
      text-decoration: none;
      background: var(--surface);
      border: 1px solid var(--border-strong);
      border-radius: 999px;
    }

    .subnav a.is-current {
      color: var(--primary-ink);
      background: var(--primary);
      border-color: var(--primary);
    }
  `,
})
export class AdmissionSubnav {
  protected readonly i18n = inject(I18n);
}
