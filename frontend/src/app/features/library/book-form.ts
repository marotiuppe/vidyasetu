import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import {
  AbstractControl,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { Router } from '@angular/router';

import { AcademicsApi, Branch } from '../../core/api/academics.api';
import { apiErrorMessage, placeServerErrors } from '../../core/api/api-error';
import { BookInput, LibraryApi } from '../../core/api/library.api';
import { AuthService } from '../../core/auth/auth.service';
import { I18n } from '../../core/i18n/i18n';
import { fieldError, orNull, parseAccessionNos } from './library-labels';

/** Limits the server also enforces; shown as client-side hints only. */
const MAX_TITLE = 200;
const MAX_PERSON = 200;
const MAX_ISBN = 20;
const MAX_CATEGORY = 100;
const MAX_SHELF = 60;

/** A school-wide account must pick the branch the book belongs to. */
function branchChosen(control: AbstractControl): ValidationErrors | null {
  return Number(control.value) > 0 ? null : { required: true };
}

/** Add a book and its first copies. Opens in the side panel; the new book then opens for its details. */
@Component({
  selector: 'sms-book-form',
  imports: [ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './book-form.html',
  styleUrl: './library.css',
})
export class BookForm {
  private readonly api = inject(LibraryApi);
  private readonly academics = inject(AcademicsApi);
  private readonly auth = inject(AuthService);
  private readonly nav = inject(Router);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  /** School-wide accounts pick a branch; branch-level users always add to their own. */
  protected readonly schoolWide = this.auth.user()?.branch_id == null;
  protected readonly fieldErr = (c: AbstractControl) => fieldError(c, this.i18n.t);

  protected readonly branches = signal<Branch[]>([]);
  protected readonly saving = signal(false);
  protected readonly error = signal<string | null>(null);

  protected readonly form = this.fb.group({
    title: ['', [Validators.required, Validators.maxLength(MAX_TITLE)]],
    author: ['', [Validators.maxLength(MAX_PERSON)]],
    isbn: ['', [Validators.maxLength(MAX_ISBN)]],
    category: ['', [Validators.maxLength(MAX_CATEGORY)]],
    publisher: ['', [Validators.maxLength(MAX_PERSON)]],
    shelf: ['', [Validators.maxLength(MAX_SHELF)]],
    branch_id: [0, this.schoolWide ? [branchChosen] : []],
    accession_nos: [''],
  });

  /** Copies that will be added from the typed list. */
  private readonly accessionText = toSignal(this.form.controls.accession_nos.valueChanges, {
    initialValue: '',
  });
  protected readonly copyCount = computed(() => parseAccessionNos(this.accessionText()).length);

  constructor() {
    if (this.schoolWide) {
      this.academics.activeBranches().subscribe({
        next: (list) => this.branches.set(list),
        error: (err: unknown) => this.error.set(apiErrorMessage(err)),
      });
    }
  }

  protected submit(): void {
    if (this.saving()) return;
    this.error.set(null);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const v = this.form.getRawValue();
    const body: BookInput = {
      title: v.title.trim(),
      author: orNull(v.author),
      isbn: orNull(v.isbn),
      category: orNull(v.category),
      publisher: orNull(v.publisher),
      shelf: orNull(v.shelf),
      branch_id: this.schoolWide ? v.branch_id : null,
      accession_nos: parseAccessionNos(v.accession_nos),
    };
    this.saving.set(true);
    this.api.createBook(body).subscribe({
      next: (book) => {
        this.saving.set(false);
        void this.nav.navigate(['/library/books', book.id]);
      },
      error: (err: unknown) => {
        this.saving.set(false);
        const message = placeServerErrors(this.form, err);
        if (message) this.error.set(message);
      },
    });
  }
}
