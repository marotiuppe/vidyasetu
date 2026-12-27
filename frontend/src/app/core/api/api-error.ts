import { HttpErrorResponse } from '@angular/common/http';
import { AbstractControl } from '@angular/forms';

type Translator = (key: string) => string;

let translate: Translator | null = null;

/** Registered by the I18n service so error codes are shown in the active language. */
export function setErrorTranslator(fn: Translator): void {
  translate = fn;
}

/** Backend error codes that have a clear, translated message (keys live in core/i18n). */
const CODE_KEYS: Record<string, string> = {
  portal_hidden: 'error.portal_hidden',
  attendance_locked: 'error.attendance_locked',
  student_logins_disabled: 'error.student_logins_disabled',
  undo_blocked: 'promotion.error.undoBlocked',
  exam_locked: 'exams.error.locked',
  teacher_clash: 'timetable.error.teacherClash',
  period_in_use: 'timetable.error.periodInUse',
  loan_limit: 'library.error.loanLimit',
  has_overdue: 'library.error.hasOverdue',
  holiday_outside_year: 'error.holiday_outside_year',
  holiday_attendance_marked: 'error.holiday_attendance_marked',
};

/** Validation error types the backend reports, with a translated message. */
const TYPE_KEYS: Record<string, string> = {
  missing: 'error.field.required',
  string_pattern_mismatch: 'error.field.format',
  string_too_short: 'error.field.tooShort',
  string_too_long: 'error.field.tooLong',
};

function fieldMessage(item: unknown): string | null {
  const { msg, type, limit } = (item ?? {}) as { msg?: unknown; type?: unknown; limit?: unknown };
  if (typeof msg !== 'string') return null;
  let key = typeof type === 'string' ? TYPE_KEYS[type] : undefined;
  if (type === 'string_too_short' && typeof limit !== 'number') key = 'error.field.required';
  if (key === undefined || translate === null) return msg;
  return translate(key).replace('{limit}', String(limit));
}

/** Translated text for a client-side error key; English only if the translator is not registered yet. */
function textFor(key: string, english: string): string {
  return translate !== null ? translate(key) : english;
}

/** Turn a backend error ({ detail: string | [{ msg }], code? }) into a message for the user. */
export function apiErrorMessage(err: unknown): string {
  if (err instanceof HttpErrorResponse) {
    const code: unknown = err.error?.code;
    const key = typeof code === 'string' ? CODE_KEYS[code] : undefined;
    if (key !== undefined && translate !== null) return translate(key);
    const detail: unknown = err.error?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      const msgs = new Set(detail.map(fieldMessage).filter((m): m is string => m !== null));
      if (msgs.size) return [...msgs].join(' ');
    }
    if (err.status === 0)
      return textFor('error.network', 'Cannot reach the server. Check your connection.');
    if (err.status === 403) return textFor('error.forbidden', 'You are not allowed to do this.');
    if (err.status === 404) return textFor('error.notFound', 'Not found.');
  }
  return textFor('error.generic', 'Something went wrong. Please try again.');
}

/** Field-level messages from a 422 response (`detail: [{ loc: ['body', 'field'], msg }]`), keyed by field name. */
export function fieldErrorsFrom(err: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!(err instanceof HttpErrorResponse) || err.status !== 422) return out;
  const detail: unknown = err.error?.detail;
  if (!Array.isArray(detail)) return out;
  for (const item of detail as unknown[]) {
    const loc: unknown = (item as { loc?: unknown })?.loc;
    const msg = fieldMessage(item);
    if (Array.isArray(loc) && loc.length > 0 && msg !== null) {
      const field = String(loc[loc.length - 1]);
      out[field] ??= msg;
    }
  }
  return out;
}

/**
 * Put 422 messages on their form controls (as a `server` error) and return the message to show
 * elsewhere, or null when every problem sat on a field.
 */
export function placeServerErrors(
  form: { get(name: string): AbstractControl | null },
  err: unknown,
): string | null {
  let placed = false;
  for (const [name, message] of Object.entries(fieldErrorsFrom(err))) {
    const control = form.get(name);
    if (control) {
      control.setErrors({ server: message });
      control.markAsTouched();
      placed = true;
    }
  }
  return placed ? null : apiErrorMessage(err);
}
