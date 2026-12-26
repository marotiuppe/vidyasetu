import { ChangeDetectionStrategy, Component, inject, input, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';

import { apiErrorMessage, placeServerErrors } from '../../core/api/api-error';
import { LeaveType, LeaveTypeInput, StaffApi } from '../../core/api/staff.api';
import { I18n } from '../../core/i18n/i18n';
import { Drawer } from '../../core/ui/drawer';
import { fieldError } from './staff-labels';

/** Leave types of the school. Everyone on the Leave tab can read them; the school owner edits them. */
@Component({
  selector: 'sms-leave-types',
  imports: [Drawer, ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './leave-types.html',
  styleUrl: './staff-table.css',
})
export class LeaveTypes {
  private readonly api = inject(StaffApi);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  readonly canWrite = input(false);

  protected readonly fieldError = (c: Parameters<typeof fieldError>[0]) =>
    fieldError(c, this.i18n.t);
  protected readonly types = signal<LeaveType[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  /** The type being edited, 'new' for a new one, or null while the panel is closed. */
  protected readonly editing = signal<LeaveType | 'new' | null>(null);
  protected readonly saving = signal(false);
  protected readonly formError = signal<string | null>(null);

  protected readonly form = this.fb.group({
    name: ['', [Validators.required, Validators.maxLength(50)]],
    days_per_year: [12, [Validators.required, Validators.min(0), Validators.max(366)]],
    is_paid: [true],
    is_active: [true],
  });

  constructor() {
    this.load();
  }

  protected startAdd(): void {
    this.form.reset({ name: '', days_per_year: 12, is_paid: true, is_active: true });
    this.formError.set(null);
    this.editing.set('new');
  }

  protected startEdit(t: LeaveType): void {
    this.form.reset({
      name: t.name,
      days_per_year: t.days_per_year,
      is_paid: t.is_paid,
      is_active: t.is_active,
    });
    this.formError.set(null);
    this.editing.set(t);
  }

  protected close(): void {
    this.editing.set(null);
  }

  protected save(): void {
    if (this.saving()) return;
    this.formError.set(null);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const v = this.form.getRawValue();
    const body: LeaveTypeInput = {
      name: v.name.trim(),
      days_per_year: v.days_per_year,
      is_paid: v.is_paid,
      is_active: v.is_active,
    };
    const current = this.editing();
    const request =
      current === 'new' || current === null
        ? this.api.createLeaveType(body)
        : this.api.updateLeaveType(current.id, body);
    this.saving.set(true);
    request.subscribe({
      next: () => {
        this.saving.set(false);
        this.editing.set(null);
        this.load();
      },
      error: (err: unknown) => {
        this.saving.set(false);
        const message = placeServerErrors(this.form, err);
        if (message) this.formError.set(message);
      },
    });
  }

  private load(): void {
    this.loading.set(true);
    this.api.leaveTypes().subscribe({
      next: (rows) => {
        this.types.set(rows);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.error.set(apiErrorMessage(err));
        this.loading.set(false);
      },
    });
  }
}
