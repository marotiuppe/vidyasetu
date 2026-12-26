import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable, toSignal } from '@angular/core/rxjs-interop';
import {
  AbstractControl,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  ValidatorFn,
  Validators,
} from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import {
  Subject,
  catchError,
  debounceTime,
  distinctUntilChanged,
  filter,
  map,
  of,
  switchMap,
  tap,
} from 'rxjs';

import { apiErrorMessage, placeServerErrors } from '../../core/api/api-error';
import {
  CERTIFICATE_TYPES,
  Certificate,
  CertificateInput,
  CertificatePrefill,
  CertificateType,
  CertificatesApi,
} from '../../core/api/certificates.api';
import { Student, StudentsApi } from '../../core/api/students.api';
import { AuthService } from '../../core/auth/auth.service';
import { CERTIFICATE_MANAGER_ROLES } from '../../core/auth/permissions';
import { I18n } from '../../core/i18n/i18n';
import { formatDate, todayIst } from '../../core/ui/dates';
import { formatPaise } from '../../core/ui/money';
import { certificateTypeKey, fieldError, orNull } from './certificate-labels';

/** Limits the server also enforces; shown as client-side hints only. */
const MAX_PURPOSE = 200;
const MAX_REASON = 300;
const MAX_TEXT = 500;

/** Set or clear the rules of a field for the chosen certificate type. */
function setRules(control: AbstractControl, required: boolean, max?: number): void {
  const rules: ValidatorFn[] = required ? [Validators.required] : [];
  if (max !== undefined) rules.push(Validators.maxLength(max));
  control.setValidators(rules);
  control.updateValueAndValidity();
}

/**
 * Issue a certificate: pick the student, see the prefilled facts, then fill the fields for the type.
 * Opens in the side panel. Clerks may issue bonafide certificates only.
 */
@Component({
  selector: 'sms-certificate-issue',
  imports: [ReactiveFormsModule, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './certificate-issue.html',
  styleUrl: './certificates.css',
})
export class CertificateIssue {
  private readonly api = inject(CertificatesApi);
  private readonly students = inject(StudentsApi);
  private readonly auth = inject(AuthService);
  private readonly route = inject(ActivatedRoute);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  /** Clerks see bonafide only; the setup roles see every type. */
  protected readonly types: CertificateType[] = this.auth.hasRole(...CERTIFICATE_MANAGER_ROLES)
    ? CERTIFICATE_TYPES
    : ['bonafide'];
  protected readonly typeKey = certificateTypeKey;
  protected readonly fieldErr = (c: AbstractControl) => fieldError(c, this.i18n.t);
  protected readonly today = todayIst();
  protected readonly dateText = (value: string | null) =>
    value ? formatDate(value, this.i18n.lang()) : '—';
  protected readonly money = formatPaise;

  // Student search and the chosen student
  protected readonly query = signal('');
  protected readonly results = signal<Student[]>([]);
  protected readonly searching = signal(false);
  protected readonly searchError = signal<string | null>(null);
  protected readonly prefill = signal<CertificatePrefill | null>(null);
  protected readonly prefillLoading = signal(false);
  protected readonly prefillError = signal<string | null>(null);

  protected readonly saving = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly issued = signal<Certificate | null>(null);
  protected readonly downloadError = signal<string | null>(null);

  protected readonly form = this.fb.group({
    type: ['bonafide' as CertificateType],
    issued_on: [this.today, Validators.required],
    purpose: [''],
    leaving_date: [''],
    reason: [''],
    conduct: [''],
    remarks: [''],
    mark_left: [true],
    allow_dues: [false],
  });

  private readonly type = toSignal(this.form.controls.type.valueChanges, {
    initialValue: this.form.controls.type.value,
  });
  private readonly allowDues = toSignal(this.form.controls.allow_dues.valueChanges, {
    initialValue: false,
  });
  /** Transfer and leaving: the only types that carry leaving details and the fee check. */
  protected readonly leaving = computed(() => this.type() !== 'bonafide');
  /** Unpaid fees that need an explicit "issue anyway" tick (never shown for bonafide). */
  protected readonly duesPaise = computed(() => {
    const p = this.prefill();
    return this.leaving() && p?.dues_paise != null && p.dues_paise > 0 ? p.dues_paise : 0;
  });
  protected readonly blockedByDues = computed(() => this.duesPaise() > 0 && !this.allowDues());
  /** Bonafide certificates need an active student; the server checks it too. */
  protected readonly blockedByStatus = computed(
    () => !this.leaving() && this.prefill() !== null && this.prefill()?.is_active === false,
  );
  protected readonly canSubmit = computed(
    () => this.prefill() !== null && !this.blockedByDues() && !this.blockedByStatus(),
  );

  private readonly load$ = new Subject<number>();
  /** The student last chosen; kept so a failed lookup can be retried. */
  private lastStudentId = 0;

  constructor() {
    this.applyRules(this.form.controls.type.value);
    this.form.controls.type.valueChanges.pipe(takeUntilDestroyed()).subscribe((t) => {
      this.applyRules(t);
      const p = this.prefill();
      if (p) this.load$.next(p.student_id);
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
          return this.students.list({ q, status: 'active' }, 1, 8).pipe(
            catchError((err: unknown) => {
              this.searchError.set(apiErrorMessage(err));
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((page) => {
        this.searching.set(false);
        if (page) {
          this.searchError.set(null);
          this.results.set(page.items);
        }
      });

    this.load$
      .pipe(
        tap(() => {
          this.prefillLoading.set(true);
          this.prefillError.set(null);
        }),
        switchMap((id) =>
          this.api.prefill(id, this.form.controls.type.value).pipe(
            catchError((err: unknown) => {
              this.prefillError.set(apiErrorMessage(err));
              return of(null);
            }),
          ),
        ),
        takeUntilDestroyed(),
      )
      .subscribe((p) => {
        this.prefillLoading.set(false);
        this.prefill.set(p);
      });

    // A student preselected from the profile page: /certificates/new?studentId=ID
    this.route.queryParamMap
      .pipe(
        map((q) => Number(q.get('studentId'))),
        filter((id) => Number.isInteger(id) && id > 0),
        takeUntilDestroyed(),
      )
      .subscribe((id) => this.choose(id));
  }

  protected onQuery(e: Event): void {
    this.query.set((e.target as HTMLInputElement).value);
  }

  protected pick(student: Student): void {
    this.choose(student.id);
  }

  /** Forget the chosen student and search again. */
  protected changeStudent(): void {
    this.lastStudentId = 0;
    this.prefill.set(null);
    this.prefillError.set(null);
    this.error.set(null);
  }

  /** A failed lookup can be retried while a student is known. */
  protected get canRetry(): boolean {
    return this.lastStudentId > 0;
  }

  protected retryPrefill(): void {
    if (this.lastStudentId > 0) this.load$.next(this.lastStudentId);
  }

  private choose(id: number): void {
    this.lastStudentId = id;
    this.prefill.set(null);
    this.error.set(null);
    this.results.set([]);
    this.query.set('');
    this.load$.next(id);
  }

  protected submit(): void {
    const p = this.prefill();
    if (!p || this.saving()) return;
    this.error.set(null);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    if (!this.canSubmit()) return;
    const v = this.form.getRawValue();
    const body: CertificateInput = {
      student_id: p.student_id,
      type: v.type,
      issued_on: v.issued_on,
    };
    if (v.type === 'bonafide') {
      body.purpose = orNull(v.purpose);
    } else {
      body.leaving_date = v.leaving_date;
      body.reason = orNull(v.reason);
      body.conduct = orNull(v.conduct);
      body.remarks = orNull(v.remarks);
      body.mark_left = v.mark_left;
      body.allow_dues = v.allow_dues;
    }
    this.saving.set(true);
    this.api.issue(body).subscribe({
      next: (cert) => {
        this.saving.set(false);
        this.issued.set(cert);
      },
      error: (err: unknown) => {
        this.saving.set(false);
        const message = placeServerErrors(this.form, err);
        if (message) this.error.set(message);
      },
    });
  }

  protected download(cert: Certificate): void {
    this.downloadError.set(null);
    this.api.downloadPdf(cert, false).subscribe({
      error: (err: unknown) => this.downloadError.set(apiErrorMessage(err)),
    });
  }

  /** Field rules follow the type: bonafide needs a purpose; transfer and leaving need the leaving details. */
  private applyRules(type: CertificateType): void {
    const f = this.form.controls;
    const bonafide = type === 'bonafide';
    setRules(f.purpose, bonafide, MAX_PURPOSE);
    setRules(f.leaving_date, !bonafide);
    setRules(f.reason, !bonafide, MAX_REASON);
    setRules(f.conduct, false, MAX_TEXT);
    setRules(f.remarks, false, MAX_TEXT);
  }
}
