import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';

import { SiteService } from '../../core/api/site.service';
import { I18n } from '../../core/i18n/i18n';
import { Icon } from '../../core/ui/icon';

const FIELDS = [
  { name: 'name', type: 'text', autocomplete: 'name' },
  { name: 'school', type: 'text', autocomplete: 'organization' },
  { name: 'email', type: 'email', autocomplete: 'email' },
  { name: 'phone', type: 'tel', autocomplete: 'tel' },
] as const;

/**
 * Enquiry band. Nothing is stored or sent by this app: the button opens the visitor's own email
 * program, or WhatsApp when the support contact set by the platform admin is a mobile number.
 */
@Component({
  selector: 'sms-landing-contact',
  imports: [ReactiveFormsModule, Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './landing-contact.html',
  styleUrl: './landing-contact.css',
})
export class LandingContact {
  protected readonly i18n = inject(I18n);
  private readonly site = inject(SiteService);
  protected readonly fields = FIELDS;
  protected readonly website = window.location.host;
  protected readonly unavailable = signal(false);
  private readonly contact = computed(() => this.site.notices()?.support_contact?.trim() ?? '');
  protected readonly email = computed(() => (this.contact().includes('@') ? this.contact() : ''));
  protected readonly phone = computed(() => (this.email() ? '' : this.contact()));

  protected readonly form = inject(NonNullableFormBuilder).group({
    name: ['', Validators.required],
    school: [''],
    email: ['', [Validators.required, Validators.email]],
    phone: [''],
    details: ['', Validators.required],
  });

  protected submit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const digits = this.phone().replace(/\D/g, '');
    if (!this.email() && digits.length < 10) {
      this.unavailable.set(true);
      return;
    }
    const v = this.form.getRawValue();
    const body = [v.details, '', v.name, v.school, v.email, v.phone].join('\n');
    const subject = this.i18n.t('public.lp.contact.subject');
    if (this.email()) {
      window.location.href =
        `mailto:${this.email()}?subject=${encodeURIComponent(subject)}` +
        `&body=${encodeURIComponent(body)}`;
      return;
    }
    // A ten digit number is taken as Indian.
    const number = digits.length === 10 ? `91${digits}` : digits;
    const text = encodeURIComponent(`${subject}\n\n${body}`);
    window.open(`https://wa.me/${number}?text=${text}`, '_blank', 'noopener');
  }
}
