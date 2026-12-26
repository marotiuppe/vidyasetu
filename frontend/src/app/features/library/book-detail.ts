import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import {
  AbstractControl,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { catchError, map, of, switchMap, tap } from 'rxjs';

import { apiErrorMessage, placeServerErrors } from '../../core/api/api-error';
import { BookDetail, LibraryApi, LoanRules } from '../../core/api/library.api';
import { AuthService } from '../../core/auth/auth.service';
import { LIBRARY_MANAGE_ROLES } from '../../core/auth/permissions';
import { I18n } from '../../core/i18n/i18n';
import { BookCopies } from './book-copies';
import { BookIssue } from './book-issue';
import { fieldError, orNull } from './library-labels';

/** One book in the side panel: details, edit, deactivate; copies and issue for managers. */
@Component({
  selector: 'sms-book-detail',
  imports: [BookCopies, BookIssue, ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './book-detail.html',
  styleUrl: './library.css',
})
export class BookDetailPage {
  private readonly api = inject(LibraryApi);
  private readonly auth = inject(AuthService);
  private readonly route = inject(ActivatedRoute);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  protected readonly canManage = this.auth.hasRole(...LIBRARY_MANAGE_ROLES);
  protected readonly fieldErr = (c: AbstractControl) => fieldError(c, this.i18n.t);

  protected readonly book = signal<BookDetail | null>(null);
  protected readonly rules = signal<LoanRules | null>(null);
  protected readonly loading = signal(true);
  protected readonly notFound = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly notice = signal<string | null>(null);
  protected readonly busy = signal(false);
  protected readonly editing = signal(false);

  protected readonly editForm = this.fb.group({
    title: ['', [Validators.required, Validators.maxLength(200)]],
    author: ['', [Validators.maxLength(200)]],
    isbn: ['', [Validators.maxLength(20)]],
    category: ['', [Validators.maxLength(100)]],
    publisher: ['', [Validators.maxLength(200)]],
    shelf: ['', [Validators.maxLength(60)]],
  });

  private bookId = 0;

  constructor() {
    this.api.rules().subscribe({
      next: (rules) => this.rules.set(rules),
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });

    this.route.paramMap
      .pipe(
        map((p) => Number(p.get('id'))),
        tap(() => {
          this.loading.set(true);
          this.notFound.set(false);
          this.error.set(null);
          this.notice.set(null);
          this.editing.set(false);
        }),
        switchMap((id) => {
          if (!Number.isInteger(id) || id <= 0) {
            this.notFound.set(true);
            this.loading.set(false);
            return of(null);
          }
          this.bookId = id;
          return this.api.book(id).pipe(
            catchError((err: unknown) => {
              if (err instanceof HttpErrorResponse && err.status === 404) {
                this.notFound.set(true);
              } else {
                this.error.set(apiErrorMessage(err));
              }
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((book) => {
        this.book.set(book);
        this.loading.set(false);
      });
  }

  /** Fetch the book again (after a loan, a return or a change made elsewhere in the panel). */
  protected reload(): void {
    if (this.bookId <= 0) return;
    this.api.book(this.bookId).subscribe({
      next: (book) => this.book.set(book),
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });
  }

  /** Copies changed in the child panel: the server returns the whole book, so show it as is. */
  protected onCopiesChanged(book: BookDetail): void {
    this.book.set(book);
  }

  protected startEdit(): void {
    const b = this.book();
    if (!b) return;
    this.editForm.reset({
      title: b.title,
      author: b.author ?? '',
      isbn: b.isbn ?? '',
      category: b.category ?? '',
      publisher: b.publisher ?? '',
      shelf: b.shelf ?? '',
    });
    this.notice.set(null);
    this.error.set(null);
    this.editing.set(true);
  }

  protected cancelEdit(): void {
    this.editing.set(false);
  }

  protected saveEdit(): void {
    if (this.busy()) return;
    this.error.set(null);
    this.notice.set(null);
    if (this.editForm.invalid) {
      this.editForm.markAllAsTouched();
      return;
    }
    const v = this.editForm.getRawValue();
    this.busy.set(true);
    this.api
      .updateBook(this.bookId, {
        title: v.title.trim(),
        author: orNull(v.author),
        isbn: orNull(v.isbn),
        category: orNull(v.category),
        publisher: orNull(v.publisher),
        shelf: orNull(v.shelf),
      })
      .subscribe({
        next: () => {
          this.busy.set(false);
          this.editing.set(false);
          this.notice.set(this.i18n.t('library.book.saved'));
          this.reload();
        },
        error: (err: unknown) => {
          this.busy.set(false);
          const message = placeServerErrors(this.editForm, err);
          if (message) this.error.set(message);
        },
      });
  }

  /** Deactivate or reactivate the title. A book with books out cannot be deactivated (the server says so). */
  protected toggleActive(): void {
    const b = this.book();
    if (!b || this.busy()) return;
    this.error.set(null);
    this.notice.set(null);
    this.busy.set(true);
    this.api.updateBook(this.bookId, { is_active: !b.is_active }).subscribe({
      next: () => {
        this.busy.set(false);
        this.notice.set(
          this.i18n.t(b.is_active ? 'library.book.deactivated' : 'library.book.reactivated'),
        );
        this.reload();
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  protected onIssued(): void {
    this.notice.set(this.i18n.t('library.book.issuedNotice'));
    this.reload();
  }
}
