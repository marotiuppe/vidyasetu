import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';

import { saveBlob } from '../ui/download';

const API = '/api/v1';

export type CertificateType = 'bonafide' | 'transfer' | 'leaving';
export type CertificateStatus = 'issued' | 'cancelled';

export const CERTIFICATE_TYPES: CertificateType[] = ['bonafide', 'transfer', 'leaving'];

/** One issued (or cancelled) certificate. Amounts and government ids are never part of it. */
export interface Certificate {
  id: number;
  type: CertificateType;
  serial_no: string;
  student_id: number;
  student_name: string;
  admission_no: string;
  class_label: string | null;
  branch_name: string;
  issued_on: string;
  purpose: string | null;
  leaving_date: string | null;
  reason: string | null;
  conduct: string | null;
  remarks: string | null;
  status: CertificateStatus;
  cancel_reason: string | null;
}

export interface CertificatePage {
  items: Certificate[];
  total: number;
  page: number;
  page_size: number;
}

export interface CertificateFilters {
  q?: string;
  type?: CertificateType | '';
}

/** What the issue form shows before anything is entered. dues_paise is null for clerks. */
export interface CertificatePrefill {
  student_id: number;
  student_name: string;
  admission_no: string;
  class_label: string | null;
  admission_date: string;
  date_of_birth: string;
  is_active: boolean;
  dues_paise: number | null;
  existing_serial: string | null;
}

export interface CertificateInput {
  student_id: number;
  type: CertificateType;
  issued_on: string;
  purpose?: string | null;
  leaving_date?: string | null;
  reason?: string | null;
  conduct?: string | null;
  remarks?: string | null;
  mark_left?: boolean;
  allow_dues?: boolean;
}

/** File name for a certificate PDF: the serial has slashes, which a file name cannot hold. */
export function certificateFilename(serial: string, duplicate: boolean): string {
  const base = serial.replace(/[\\/]/g, '-');
  return duplicate ? `certificate-${base}-duplicate.pdf` : `certificate-${base}.pdf`;
}

/** Typed client for student certificates. The server scopes every call to the user's school and branch. */
@Injectable({ providedIn: 'root' })
export class CertificatesApi {
  private readonly http = inject(HttpClient);

  list(filters: CertificateFilters, page: number, pageSize: number): Observable<CertificatePage> {
    let params = new HttpParams().set('page', page).set('page_size', pageSize);
    if (filters.q?.trim()) params = params.set('q', filters.q.trim());
    if (filters.type) params = params.set('type', filters.type);
    return this.http.get<CertificatePage>(`${API}/certificates`, { params });
  }

  get(id: number): Observable<Certificate> {
    return this.http.get<Certificate>(`${API}/certificates/${id}`);
  }

  prefill(studentId: number, type: CertificateType): Observable<CertificatePrefill> {
    const params = new HttpParams().set('student_id', studentId).set('type', type);
    return this.http.get<CertificatePrefill>(`${API}/certificates/prefill`, { params });
  }

  issue(body: CertificateInput): Observable<Certificate> {
    return this.http.post<Certificate>(`${API}/certificates`, body);
  }

  cancel(id: number, reason: string): Observable<Certificate> {
    return this.http.post<Certificate>(`${API}/certificates/${id}/cancel`, { reason });
  }

  /** Fetch the certificate PDF and save it. A duplicate copy is marked as such on the page. */
  downloadPdf(cert: Pick<Certificate, 'id' | 'serial_no'>, duplicate: boolean): Observable<void> {
    const params = new HttpParams().set('duplicate', duplicate);
    return this.http
      .get(`${API}/certificates/${cert.id}/pdf`, { params, responseType: 'blob' })
      .pipe(map((blob) => saveBlob(blob, certificateFilename(cert.serial_no, duplicate))));
  }
}
