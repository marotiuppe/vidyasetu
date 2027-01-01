import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

const API = '/api/v1/fees/receipt-submissions';

export type ReceiptStatus = 'pending' | 'approved' | 'rejected';
export const RECEIPT_STATUSES: ReceiptStatus[] = ['pending', 'approved', 'rejected'];

/** Whether parents may upload receipts, and the UPI details to pay to. */
export interface ReceiptInfo {
  enabled: boolean;
  upi_id: string | null;
  payee_name: string | null;
}

export interface ReceiptSubmission {
  id: number;
  invoice_id: number;
  invoice_no: string;
  invoice_title: string;
  student_id: number;
  student_name: string;
  amount_paise: number;
  balance_paise: number;
  utr_number: string;
  paid_on: string;
  status: ReceiptStatus;
  rejection_reason: string | null;
  created_at: string;
  reviewed_at: string | null;
  payment_id: number | null;
}

export interface ReceiptPage {
  items: ReceiptSubmission[];
  total: number;
  page: number;
  page_size: number;
}

export interface NewReceipt {
  invoice_id: number;
  amount_paise: number;
  utr_number: string;
  paid_on: string;
  file: File;
}

/** Typed client for payment receipt uploads and their manual approval. */
@Injectable({ providedIn: 'root' })
export class FeeReceiptsApi {
  private readonly http = inject(HttpClient);

  info(): Observable<ReceiptInfo> {
    return this.http.get<ReceiptInfo>(`${API}/info`);
  }

  /** Parents and students see their own children's receipts; staff see their branch. */
  list(status: ReceiptStatus | '', page: number, pageSize: number): Observable<ReceiptPage> {
    let params = new HttpParams().set('page', page).set('page_size', pageSize);
    if (status) params = params.set('status', status);
    return this.http.get<ReceiptPage>(API, { params });
  }

  submit(body: NewReceipt): Observable<ReceiptSubmission> {
    const form = new FormData();
    form.append('invoice_id', String(body.invoice_id));
    form.append('amount_paise', String(body.amount_paise));
    form.append('utr_number', body.utr_number);
    form.append('paid_on', body.paid_on);
    form.append('file', body.file, body.file.name);
    return this.http.post<ReceiptSubmission>(API, form);
  }

  /** The screenshot as a blob; fetched with the auth header, so it cannot be an img src. */
  image(id: number): Observable<Blob> {
    return this.http.get(`${API}/${id}/image`, { responseType: 'blob' });
  }

  approve(id: number): Observable<ReceiptSubmission> {
    return this.http.post<ReceiptSubmission>(`${API}/${id}/approve`, {});
  }

  reject(id: number, reason: string): Observable<ReceiptSubmission> {
    return this.http.post<ReceiptSubmission>(`${API}/${id}/reject`, { reason });
  }
}
