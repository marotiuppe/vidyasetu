import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  input,
  output,
  signal,
  untracked,
} from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { catchError, debounceTime, distinctUntilChanged, map, of, switchMap } from 'rxjs';

import { apiErrorMessage, placeServerErrors } from '../../core/api/api-error';
import { BookDetail, Borrower, LibraryApi, LoanIssue, LoanRules } from '../../core/api/library.api';
import { I18n } from '../../core/i18n/i18n';
import { todayIst } from '../../core/ui/dates';
import { addDays } from './library-labels';

/**
 * Lend a copy of this book: pick an available copy, find the borrower (a student or a staff member of
 * the same branch), and set the due date. The date starts at the loan period from the rules.
 */
@Component({
  selector: 'sms-book-issue',
  imports: [ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './book-issue.html',
  styleUrl: './library.css',
})
export class BookIssue {
  private readonly api = inject(LibraryApi);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  readonly book = input.required<BookDetail>();
  readonly rules = input<LoanRules | null>(null);
  /** A loan was issued: the parent reloads the book so the counts are right. */
  readonly issued = output<void>();

  protected readonly today = todayIst();
  protected readonly available = computed(() =>
    this.book().copies.filter((c) => c.status === 'available'),
  );
  /** Offered only when the title is active and a copy is on the shelf. */
  protected readonly canIssue = computed(
    () => this.book().is_active && this.available().length > 0,
  );

  protected readonly form = this.fb.group({
    copy_id: [0, [Validators.min(1)]],
    due_on: [this.today, [Validators.required]],
  });

  protected readonly query = signal('');
  protected readonly results = signal<Borrower[]>([]);
  protected readonly searching = signal(false);
  protected readonly searchError = signal<string | null>(null);
  protected readonly chosen = signal<Borrower | null>(null);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);

  constructor() {
    // Start the due date at today + the loan period, once the rules are known and the user has not set it.
    effect(() => {
      const r = this.rules();
      untracked(() => {
        if (!r || this.form.controls.due_on.dirty) return;
        this.form.controls.due_on.setValue(addDays(this.today, r.loan_days), { emitEvent: false });
      });
    });

    toObservable(this.query)
      .pipe(
        debounceTime(250),
        map((q) => q.trim()),
        distinctUntilChanged(),
        switchMap((q) => {
          if (q.length < 2) {
            this.results.set([]);
            this.searching.set(false);
            return of(null);
          }
          this.searching.set(true);
          return this.api.borrowers(this.book().id, q).pipe(
            catchError((err: unknown) => {
              this.searchError.set(apiErrorMessage(err));
              this.searching.set(false);
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((list) => {
        this.searching.set(false);
        if (list) {
          this.searchError.set(null);
          this.results.set(list);
        }
      });
  }

  protected onQuery(e: Event): void {
    this.query.set((e.target as HTMLInputElement).value);
  }

  protected choose(person: Borrower): void {
    this.chosen.set(person);
    this.results.set([]);
    this.query.set('');
    this.error.set(null);
  }

  protected changeBorrower(): void {
    this.chosen.set(null);
    this.error.set(null);
  }

  protected submit(): void {
    if (this.busy()) return;
    this.error.set(null);
    const person = this.chosen();
    if (!person) {
      this.error.set(this.i18n.t('library.issue.noBorrower'));
      return;
    }
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const v = this.form.getRawValue();
    if (v.copy_id <= 0) {
      this.error.set(this.i18n.t('library.issue.noCopy'));
      return;
    }
    if (v.due_on < this.today) {
      this.error.set(this.i18n.t('library.issue.dueInPast'));
      return;
    }
    const body: LoanIssue = { copy_id: v.copy_id, due_on: v.due_on };
    if (person.student_id !== null) body.student_id = person.student_id;
    else if (person.user_id !== null) body.user_id = person.user_id;

    this.busy.set(true);
    this.api.issue(body).subscribe({
      next: () => {
        this.busy.set(false);
        this.chosen.set(null);
        this.form.controls.copy_id.setValue(0);
        this.form.controls.due_on.reset(this.defaultDue());
        this.issued.emit();
      },
      error: (err: unknown) => {
        this.busy.set(false);
        const message = placeServerErrors(this.form, err);
        if (message) this.error.set(message);
      },
    });
  }

  private defaultDue(): string {
    const r = this.rules();
    return r ? addDays(this.today, r.loan_days) : this.today;
  }
}
