import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  input,
  output,
  signal,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';

import { apiErrorMessage } from '../../core/api/api-error';
import {
  BookDetail,
  CopyStatus,
  CopyStatusSetting,
  LibraryApi,
  LibraryCopy,
} from '../../core/api/library.api';
import { I18n } from '../../core/i18n/i18n';
import { copyStatusBadge, copyStatusKey, parseAccessionNos } from './library-labels';

/** Statuses a manager can move a copy to from each status. An issued copy changes only by a return. */
const NEXT_STATUSES: Record<CopyStatus, CopyStatusSetting[]> = {
  available: ['lost', 'withdrawn'],
  issued: [],
  lost: ['available', 'withdrawn'],
  withdrawn: ['available'],
};

/** Copies of one book: the list with status changes, and adding copies by accession number. */
@Component({
  selector: 'sms-book-copies',
  imports: [ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './book-copies.html',
  styleUrl: './library.css',
})
export class BookCopies {
  private readonly api = inject(LibraryApi);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  readonly book = input.required<BookDetail>();
  /** The whole book after a change (the server returns it). */
  readonly changed = output<BookDetail>();

  protected readonly statusKey = copyStatusKey;
  protected readonly statusBadge = copyStatusBadge;
  protected readonly nextStatuses = (copy: LibraryCopy) => NEXT_STATUSES[copy.status];

  protected readonly form = this.fb.group({ accession_nos: [''] });
  private readonly typed = toSignal(this.form.controls.accession_nos.valueChanges, {
    initialValue: '',
  });
  protected readonly typedCount = computed(() => parseAccessionNos(this.typed()).length);

  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly notice = signal<string | null>(null);

  protected setStatus(copy: LibraryCopy, status: CopyStatusSetting): void {
    if (this.busy()) return;
    this.error.set(null);
    this.notice.set(null);
    this.busy.set(true);
    this.api.setCopyStatus(copy.id, status).subscribe({
      next: (book) => {
        this.busy.set(false);
        this.notice.set(this.i18n.t('library.copies.updated', { accession: copy.accession_no }));
        this.changed.emit(book);
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  protected addCopies(): void {
    if (this.busy()) return;
    this.error.set(null);
    this.notice.set(null);
    const numbers = parseAccessionNos(this.form.getRawValue().accession_nos);
    if (numbers.length === 0) {
      this.error.set(this.i18n.t('library.copies.none'));
      return;
    }
    this.busy.set(true);
    this.api.addCopies(this.book().id, numbers).subscribe({
      next: (book) => {
        this.busy.set(false);
        this.form.reset({ accession_nos: '' });
        this.notice.set(this.i18n.t('library.copies.added', { count: numbers.length }));
        this.changed.emit(book);
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }
}
