import { AbstractControl } from '@angular/forms';

import { CertificateStatus, CertificateType } from '../../core/api/certificates.api';

type Translate = (key: string) => string;

export function certificateTypeKey(type: CertificateType): string {
  return `certificates.type.${type}`;
}

export function certificateStatusKey(status: CertificateStatus): string {
  return `certificates.status.${status}`;
}

export function certificateStatusBadge(status: CertificateStatus): string {
  return status === 'issued' ? 'badge badge-success' : 'badge badge-danger';
}

/** Text for a form control's first problem, or null while the control has not been touched. */
export function fieldError(control: AbstractControl, t: Translate): string | null {
  const errors = control.errors;
  if (!errors || (!control.touched && !control.dirty)) return null;
  if (typeof errors['server'] === 'string') return errors['server'];
  if (errors['required']) return t('certificates.form.required');
  if (errors['maxlength']) return t('certificates.form.tooLong');
  return t('certificates.form.invalid');
}

/** Empty text becomes null for optional certificate fields. */
export function orNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === '' ? null : trimmed;
}
