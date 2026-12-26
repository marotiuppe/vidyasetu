import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  input,
  output,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';

import { apiErrorMessage } from '../../core/api/api-error';
import { LeaveBalance, LeaveType, StaffApi } from '../../core/api/staff.api';
import { I18n } from '../../core/i18n/i18n';
import { todayIst } from '../../core/ui/dates';
import { daysText, fieldError, orNull } from './staff-labels';

/** Form to apply for leave. Half days are offered only for a single day. */
@Component({
  selector: 'sms-leave-apply',
  imports: [ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './leave-apply.html',
  styleUrl: './staff-table.css',
})
export class LeaveApply {
  private readonly api = inject(StaffApi);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  /** Remaining balances, used to show how many days are left next to each paid type. */
  readonly balances = input<LeaveBalance[]>([]);
  readonly saved = output<void>();
  readonly cancelled = output<void>();

  protected readonly daysText = daysText;
  protected readonly fieldError = (c: Parameters<typeof fieldError>[0]) =>
    fieldError(c, this.i18n.t);
  protected readonly types = signal<LeaveType[]>([]);
  protected readonly loading = signal(true);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);

  protected readonly form = this.fb.group({
    leave_type_id: [0, [Validators.required, Validators.min(1)]],
    from_date: [todayIst(), Validators.required],
    to_date: [todayIst(), Validators.required],
    half_day: [false],
    reason: ['', Validators.maxLength(500)],
  });

  private readonly formTick = toSignal(this.form.valueChanges, { initialValue: null });
  protected readonly singleDay = computed(() => {
    this.formTick();
    const v = this.form.getRawValue();
    return v.from_date === v.to_date;
  });
  protected readonly rangeInvalid = computed(() => {
    this.formTick();
    const v = this.form.getRawValue();
    return v.from_date !== '' && v.to_date !== '' && v.to_date < v.from_date;
  });

  constructor() {
    this.api.leaveTypes().subscribe({
      next: (rows) => {
        const active = rows.filter((t) => t.is_active);
        this.types.set(active);
        this.loading.set(false);
        if (active.length && this.form.controls.leave_type_id.value === 0) {
          this.form.controls.leave_type_id.setValue(active[0].id);
        }
      },
      error: (err: unknown) => {
        this.error.set(apiErrorMessage(err));
        this.loading.set(false);
      },
    });

    // A half day needs a single date: clear the tick when the range grows.
    this.form.valueChanges.pipe(takeUntilDestroyed()).subscribe(() => {
      const v = this.form.getRawValue();
      if (v.half_day && v.from_date !== v.to_date) {
        this.form.patchValue({ half_day: false }, { emitEvent: false });
      }
    });
  }

  /** Option text for a type; paid types also show the days left. */
  protected optionText(t: LeaveType): string {
    const balance = this.balances().find((b) => b.leave_type_id === t.id);
    if (!t.is_paid || !balance) return t.name;
    return this.i18n.t('staff.leave.optionLeft', {
      name: t.name,
      days: daysText(balance.remaining_half_days, this.i18n.lang()),
    });
  }

  protected save(): void {
    if (this.busy()) return;
    this.error.set(null);
    if (this.rangeInvalid()) {
      this.error.set(this.i18n.t('staff.leave.rangeInvalid'));
      return;
    }
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const v = this.form.getRawValue();
    this.busy.set(true);
    this.api
      .applyLeave({
        leave_type_id: v.leave_type_id,
        from_date: v.from_date,
        to_date: v.to_date,
        half_day: v.half_day && v.from_date === v.to_date,
        reason: orNull(v.reason),
      })
      .subscribe({
        next: () => {
          this.busy.set(false);
          this.saved.emit();
        },
        error: (err: unknown) => {
          this.busy.set(false);
          this.error.set(apiErrorMessage(err));
        },
      });
  }
}
