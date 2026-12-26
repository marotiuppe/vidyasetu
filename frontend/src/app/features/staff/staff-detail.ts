import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { catchError, map, of, switchMap, tap } from 'rxjs';

import { apiErrorMessage, placeServerErrors } from '../../core/api/api-error';
import { StaffApi, StaffMember, StaffProfileInput } from '../../core/api/staff.api';
import { AuthService } from '../../core/auth/auth.service';
import { PAYROLL_ROLES, STAFF_PROFILE_WRITE_ROLES } from '../../core/auth/permissions';
import { ROLE_LABEL_KEYS } from '../../core/layout/nav';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { StaffSalary } from './staff-salary';
import { fieldError, orNull } from './staff-labels';

/** Profile of one staff member, shown in the side panel. Salary lines appear only for payroll roles. */
@Component({
  selector: 'sms-staff-detail',
  imports: [ReactiveFormsModule, StaffSalary],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './staff-detail.html',
  styleUrl: './staff-table.css',
})
export class StaffDetail {
  private readonly api = inject(StaffApi);
  private readonly auth = inject(AuthService);
  private readonly route = inject(ActivatedRoute);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  protected readonly roleKeys = ROLE_LABEL_KEYS;
  protected readonly fieldError = (c: Parameters<typeof fieldError>[0]) =>
    fieldError(c, this.i18n.t);
  protected readonly canEditProfile = this.auth.hasRole(...STAFF_PROFILE_WRITE_ROLES);
  protected readonly canSeePay = this.auth.hasRole(...PAYROLL_ROLES);

  protected readonly member = signal<StaffMember | null>(null);
  protected readonly loading = signal(true);
  protected readonly notFound = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly editing = signal(false);
  protected readonly saving = signal(false);
  protected readonly notice = signal<string | null>(null);
  /** Own salary is shown read-only: nobody may change their own salary lines. */
  protected readonly isSelf = computed(() => this.member()?.user_id === this.auth.user()?.id);

  protected readonly form = this.fb.group({
    employee_code: ['', Validators.maxLength(40)],
    designation: ['', Validators.maxLength(120)],
    department: ['', Validators.maxLength(120)],
    joining_date: [''],
    leaving_date: [''],
    qualification: ['', Validators.maxLength(200)],
    date_of_birth: [''],
    address: ['', Validators.maxLength(500)],
    emergency_contact: ['', Validators.maxLength(200)],
  });

  constructor() {
    this.route.paramMap
      .pipe(
        map((p) => Number(p.get('userId'))),
        tap(() => {
          this.loading.set(true);
          this.notFound.set(false);
          this.error.set(null);
          this.editing.set(false);
        }),
        switchMap((id) => {
          if (!Number.isInteger(id) || id <= 0) {
            this.notFound.set(true);
            this.loading.set(false);
            return of(null);
          }
          return this.api.member(id).pipe(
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
      .subscribe((m) => {
        this.member.set(m);
        this.loading.set(false);
      });
  }

  protected startEdit(): void {
    const m = this.member();
    if (!m) return;
    this.form.reset({
      employee_code: m.employee_code ?? '',
      designation: m.designation ?? '',
      department: m.department ?? '',
      joining_date: m.joining_date ?? '',
      leaving_date: m.leaving_date ?? '',
      qualification: m.qualification ?? '',
      date_of_birth: m.date_of_birth ?? '',
      address: m.address ?? '',
      emergency_contact: m.emergency_contact ?? '',
    });
    this.error.set(null);
    this.notice.set(null);
    this.editing.set(true);
  }

  protected cancelEdit(): void {
    this.editing.set(false);
    this.error.set(null);
  }

  protected save(): void {
    const m = this.member();
    if (!m || this.saving()) return;
    this.error.set(null);
    this.notice.set(null);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const v = this.form.getRawValue();
    const body: StaffProfileInput = {
      employee_code: orNull(v.employee_code),
      designation: orNull(v.designation),
      department: orNull(v.department),
      joining_date: orNull(v.joining_date),
      leaving_date: orNull(v.leaving_date),
      qualification: orNull(v.qualification),
      date_of_birth: orNull(v.date_of_birth),
      address: orNull(v.address),
      emergency_contact: orNull(v.emergency_contact),
    };
    this.saving.set(true);
    this.api.updateProfile(m.user_id, body).subscribe({
      next: (updated) => {
        this.saving.set(false);
        this.member.set(updated);
        this.editing.set(false);
        this.notice.set(this.i18n.t('staff.detail.saved'));
      },
      error: (err: unknown) => {
        this.saving.set(false);
        const message = placeServerErrors(this.form, err);
        if (message) this.error.set(message);
      },
    });
  }

  protected dateText(value: string | null): string {
    return formatDate(value, this.i18n.lang()) || '—';
  }
}
