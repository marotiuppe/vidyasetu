import { AbstractControl } from '@angular/forms';

import { LeaveStatus, PaymentMode, RunStatus, SalaryKind } from '../../core/api/staff.api';
import { localeOf } from '../../core/ui/dates';

type Translate = (key: string, params?: Record<string, string | number>) => string;

export function leaveStatusKey(status: LeaveStatus): string {
  return `staff.leave.status.${status}`;
}

export function leaveStatusBadge(status: LeaveStatus): string {
  if (status === 'approved') return 'badge badge-success';
  if (status === 'pending') return 'badge badge-warn';
  if (status === 'rejected') return 'badge badge-danger';
  return 'badge badge-muted';
}

export function runStatusKey(status: RunStatus): string {
  return `staff.run.status.${status}`;
}

export function runStatusBadge(status: RunStatus): string {
  return status === 'finalised' ? 'badge badge-success' : 'badge badge-warn';
}

export function kindKey(kind: SalaryKind): string {
  return `staff.salary.kind.${kind}`;
}

export function modeKey(mode: PaymentMode): string {
  return `staff.pay.mode.${mode}`;
}

/** "March 2026" in the active language. The month is a calendar value, so it is read in UTC. */
export function monthLabel(year: number, month: number, lang: string): string {
  return new Intl.DateTimeFormat(localeOf(lang), {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(year, month - 1, 15)));
}

/** Month name only, for the month picker. */
export function monthName(month: number, lang: string): string {
  return new Intl.DateTimeFormat(localeOf(lang), { month: 'long', timeZone: 'UTC' }).format(
    new Date(Date.UTC(2000, month - 1, 15)),
  );
}

/** Leave is stored in half days; the screens show days (2 half days = 1, 3 = 1.5). */
export function daysText(halfDays: number, lang: string): string {
  return new Intl.NumberFormat(localeOf(lang), { maximumFractionDigits: 1 }).format(halfDays / 2);
}

/** Text for a form control's first problem, or null while the control has not been touched. */
export function fieldError(control: AbstractControl, t: Translate): string | null {
  const errors = control.errors;
  if (!errors || (!control.touched && !control.dirty)) return null;
  if (typeof errors['server'] === 'string') return errors['server'];
  if (errors['required']) return t('staff.form.required');
  if (errors['maxlength']) return t('staff.form.tooLong');
  if (errors['min'] || errors['max']) return t('staff.form.range');
  return t('staff.form.invalid');
}

/** Empty text becomes null for optional profile fields. */
export function orNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === '' ? null : trimmed;
}
