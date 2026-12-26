import { AbstractControl } from '@angular/forms';

import { CopyStatus, Loan, LoanFilter } from '../../core/api/library.api';

type Translate = (key: string) => string;

export const LOAN_FILTERS: LoanFilter[] = ['open', 'overdue', 'returned', 'fines'];

export function copyStatusKey(status: CopyStatus): string {
  return `library.copy.${status}`;
}

export function copyStatusBadge(status: CopyStatus): string {
  switch (status) {
    case 'available':
      return 'badge badge-success';
    case 'issued':
      return 'badge badge-warn';
    case 'lost':
      return 'badge badge-danger';
    case 'withdrawn':
      return 'badge badge-muted';
  }
}

export function loanFilterKey(filter: LoanFilter): string {
  return `library.filter.${filter}`;
}

/** Where a loan stands: still out (open or overdue), returned, or lost. */
export function loanState(loan: Loan): 'open' | 'overdue' | 'returned' | 'lost' {
  if (loan.returned_on) return loan.outcome === 'lost' ? 'lost' : 'returned';
  return loan.overdue_days > 0 ? 'overdue' : 'open';
}

export function loanStateKey(loan: Loan): string {
  return `library.state.${loanState(loan)}`;
}

export function loanStateBadge(loan: Loan): string {
  switch (loanState(loan)) {
    case 'open':
      return 'badge badge-muted';
    case 'overdue':
      return 'badge badge-danger';
    case 'returned':
      return 'badge badge-success';
    case 'lost':
      return 'badge badge-danger';
  }
}

/** Text for a form control's first problem, or null while the control has not been touched. */
export function fieldError(control: AbstractControl, t: Translate): string | null {
  const errors = control.errors;
  if (!errors || (!control.touched && !control.dirty)) return null;
  if (typeof errors['server'] === 'string') return errors['server'];
  if (errors['required']) return t('library.form.required');
  if (errors['maxlength']) return t('library.form.tooLong');
  if (errors['min'] || errors['max']) return t('library.form.outOfRange');
  return t('library.form.invalid');
}

/** Empty text becomes null for optional book fields. */
export function orNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === '' ? null : trimmed;
}

/**
 * Accession numbers typed as a list, separated by commas or new lines. Blanks and repeats within
 * the list are dropped; the server checks each number against the branch.
 */
export function parseAccessionNos(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of text.split(/[,\n\r]+/)) {
    const value = raw.trim();
    if (value && !seen.has(value)) {
      seen.add(value);
      out.push(value);
    }
  }
  return out;
}

/** Add whole days to a YYYY-MM-DD date (calendar arithmetic in UTC, so no time-zone shift). */
export function addDays(isoDate: string, days: number): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}
