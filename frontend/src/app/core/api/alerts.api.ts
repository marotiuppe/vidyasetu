import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

const API = '/api/v1/notifications';

/** Alert kinds the school can switch on (see the Automation Center). */
export type AlertEventType =
  | 'attendance_absent'
  | 'homework'
  | 'notice'
  | 'result_published'
  | 'fee_payment'
  | 'fee_due';

/** Values an alert carries; the message text is built from these on the client. */
export type AlertParams = Record<string, string | number | null>;

export interface AlertItem {
  id: number;
  event_type: AlertEventType | string;
  params: AlertParams;
  student_id: number | null;
  student_name: string | null;
  created_at: string;
  read_at: string | null;
}

export interface AlertPage {
  items: AlertItem[];
  total: number;
  page: number;
  page_size: number;
  unread: number;
}

export interface AlertFilters {
  unread_only?: boolean;
  page?: number;
  page_size?: number;
}

/** Typed client for the in-app alerts of the signed-in parent or student. */
@Injectable({ providedIn: 'root' })
export class AlertsApi {
  private readonly http = inject(HttpClient);

  list(filters: AlertFilters = {}): Observable<AlertPage> {
    let params = new HttpParams();
    if (filters.unread_only) params = params.set('unread_only', true);
    if (filters.page) params = params.set('page', filters.page);
    if (filters.page_size) params = params.set('page_size', filters.page_size);
    return this.http.get<AlertPage>(API, { params });
  }

  unreadCount(): Observable<{ unread: number }> {
    return this.http.get<{ unread: number }>(`${API}/unread-count`);
  }

  markRead(id: number): Observable<void> {
    return this.http.post<void>(`${API}/${id}/read`, {});
  }

  markAllRead(): Observable<void> {
    return this.http.post<void>(`${API}/read-all`, {});
  }
}
