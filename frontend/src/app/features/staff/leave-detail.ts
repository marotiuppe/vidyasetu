import { ChangeDetectionStrategy, Component, inject, input, output, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';

import { apiErrorMessage } from '../../core/api/api-error';
import { LeaveRequest, StaffApi } from '../../core/api/staff.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { daysText, leaveStatusBadge, leaveStatusKey, orNull } from './staff-labels';
import { Confirm } from '../../core/ui/confirm';

/** One leave request in the side panel: approve or reject (approvers), or cancel it (applicant or approver). */
@Component({
  selector: 'sms-leave-detail',
  imports: [ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './leave-detail.html',
  styleUrl: './staff-table.css',
})
export class LeaveDetail {
  private readonly confirm = inject(Confirm);
  private readonly api = inject(StaffApi);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  readonly leave = input.required<LeaveRequest>();
  readonly changed = output<void>();

  protected readonly statusKey = leaveStatusKey;
  protected readonly statusBadge = leaveStatusBadge;
  protected readonly daysText = daysText;

  protected readonly note = this.fb.control('', Validators.maxLength(500));
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);

  protected dates(r: LeaveRequest): string {
    const from = formatDate(r.from_date, this.i18n.lang());
    if (r.from_date === r.to_date) return from;
    return `${from} – ${formatDate(r.to_date, this.i18n.lang())}`;
  }

  protected approve(): void {
    this.decide((id, note) => this.api.approveLeave(id, note));
  }

  protected reject(): void {
    this.decide((id, note) => this.api.rejectLeave(id, note));
  }

  protected async cancel(): Promise<void> {
    if (this.busy()) return;
    if (!(await this.confirm.ask(this.i18n.t('staff.leave.confirmCancel'), 'confirm.cancelLeave')))
      return;
    this.run(this.api.cancelLeave(this.leave().id));
  }

  private decide(
    request: (id: number, note: string | null) => ReturnType<StaffApi['approveLeave']>,
  ): void {
    if (this.busy()) return;
    if (this.note.invalid) {
      this.note.markAsTouched();
      return;
    }
    this.run(request(this.leave().id, orNull(this.note.value)));
  }

  private run(call: ReturnType<StaffApi['approveLeave']>): void {
    this.busy.set(true);
    this.error.set(null);
    call.subscribe({
      next: () => {
        this.busy.set(false);
        this.changed.emit();
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }
}
