import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

const API = '/api/v1/automation';

/** The automation switches, in the order the Automation Center shows them. */
export const AUTOMATION_RULE_KEYS = [
  'attendance_absent',
  'homework',
  'notice',
  'result_published',
  'fee_payment',
  'fee_due',
] as const;

export type AutomationRuleKey = (typeof AUTOMATION_RULE_KEYS)[number];

export interface AutomationRule {
  key: AutomationRuleKey;
  enabled: boolean;
}

export interface AutomationState {
  rules: AutomationRule[];
  /** False for roles that may only look (the headmaster). */
  can_edit: boolean;
}

export interface AutomationLogItem {
  id: number;
  event_type: string;
  recipient_name: string | null;
  student_name: string | null;
  created_at: string;
  read_at: string | null;
  status: 'sent' | 'cancelled' | string;
}

export interface AutomationLogPage {
  items: AutomationLogItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface AutomationLogFilters {
  event_type?: string;
  page?: number;
  page_size?: number;
}

/** Typed client for the Automation Center (switches, delivery log, manual fee reminders). */
@Injectable({ providedIn: 'root' })
export class AutomationApi {
  private readonly http = inject(HttpClient);

  get(): Observable<AutomationState> {
    return this.http.get<AutomationState>(API);
  }

  setRule(key: AutomationRuleKey, enabled: boolean): Observable<AutomationState> {
    return this.http.put<AutomationState>(`${API}/rules/${key}`, { enabled });
  }

  log(filters: AutomationLogFilters = {}): Observable<AutomationLogPage> {
    let params = new HttpParams();
    if (filters.event_type) params = params.set('event_type', filters.event_type);
    if (filters.page) params = params.set('page', filters.page);
    if (filters.page_size) params = params.set('page_size', filters.page_size);
    return this.http.get<AutomationLogPage>(`${API}/log`, { params });
  }

  /** Creates the overdue fee alerts now, as the hourly job does. */
  runFeeReminders(): Observable<{ created: number }> {
    return this.http.post<{ created: number }>(`${API}/fee-reminders/run`, {});
  }
}
