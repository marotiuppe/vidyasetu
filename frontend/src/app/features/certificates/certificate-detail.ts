import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { catchError, map, of, switchMap, tap } from 'rxjs';

import { apiErrorMessage } from '../../core/api/api-error';
import { Certificate, CertificatesApi } from '../../core/api/certificates.api';
import { AuthService } from '../../core/auth/auth.service';
import { CERTIFICATE_MANAGER_ROLES } from '../../core/auth/permissions';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import {
  certificateStatusBadge,
  certificateStatusKey,
  certificateTypeKey,
  fieldError,
} from './certificate-labels';

/** One certificate, shown in the side panel: downloads, and cancel for the setup roles. */
@Component({
  selector: 'sms-certificate-detail',
  imports: [ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './certificate-detail.html',
  styleUrl: './certificates.css',
})
export class CertificateDetail {
  private readonly api = inject(CertificatesApi);
  private readonly auth = inject(AuthService);
  private readonly route = inject(ActivatedRoute);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  protected readonly typeKey = certificateTypeKey;
  protected readonly statusKey = certificateStatusKey;
  protected readonly statusBadge = certificateStatusBadge;
  protected readonly dateText = (value: string | null) =>
    value ? formatDate(value, this.i18n.lang()) : '—';
  protected readonly fieldError = (c: Parameters<typeof fieldError>[0]) =>
    fieldError(c, this.i18n.t);
  protected readonly canCancel = this.auth.hasRole(...CERTIFICATE_MANAGER_ROLES);

  protected readonly cert = signal<Certificate | null>(null);
  protected readonly loading = signal(true);
  protected readonly notFound = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly busy = signal(false);
  protected readonly notice = signal<string | null>(null);
  protected readonly cancelOpen = signal(false);

  protected readonly cancelForm = this.fb.group({
    reason: ['', [Validators.required, Validators.maxLength(300)]],
    confirm: [false, Validators.requiredTrue],
  });

  constructor() {
    this.route.paramMap
      .pipe(
        map((p) => Number(p.get('id'))),
        tap(() => {
          this.loading.set(true);
          this.notFound.set(false);
          this.error.set(null);
          this.notice.set(null);
          this.cancelOpen.set(false);
        }),
        switchMap((id) => {
          if (!Number.isInteger(id) || id <= 0) {
            this.notFound.set(true);
            this.loading.set(false);
            return of(null);
          }
          return this.api.get(id).pipe(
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
      .subscribe((c) => {
        this.cert.set(c);
        this.loading.set(false);
      });
  }

  protected download(duplicate: boolean): void {
    const c = this.cert();
    if (!c || this.busy()) return;
    this.error.set(null);
    this.busy.set(true);
    this.api.downloadPdf(c, duplicate).subscribe({
      next: () => this.busy.set(false),
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  protected openCancel(): void {
    this.cancelForm.reset({ reason: '', confirm: false });
    this.error.set(null);
    this.notice.set(null);
    this.cancelOpen.set(true);
  }

  protected closeCancel(): void {
    this.cancelOpen.set(false);
    this.error.set(null);
  }

  protected cancel(): void {
    const c = this.cert();
    if (!c || this.busy()) return;
    this.error.set(null);
    this.notice.set(null);
    if (this.cancelForm.invalid) {
      this.cancelForm.markAllAsTouched();
      return;
    }
    this.busy.set(true);
    this.api.cancel(c.id, this.cancelForm.getRawValue().reason.trim()).subscribe({
      next: (updated) => {
        this.busy.set(false);
        this.cert.set(updated);
        this.cancelOpen.set(false);
        this.notice.set(this.i18n.t('certificates.detail.cancelled'));
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }
}
