import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

const API = '/api/v1/dashboard';

/** One number on the home page. `total` is set when the value is a part of something (e.g. marked of expected). */
export interface DashboardStat {
  key: string;
  value: number;
  total: number | null;
}

export type TodayStatus = 'present' | 'absent' | 'leave';

/** A child linked to a parent or student account. */
export interface DashboardChild {
  student_id: number;
  name: string;
  class_label: string | null;
  attendance_percent: number | null;
  today_status: TodayStatus | null;
  fees_due_paise: number | null;
  homework_count: number | null;
  /** Oldest due date among unpaid invoices. */
  fees_due_date: string | null;
  /** Today's lessons; null when the school has no timetable for families. */
  lessons: { id: number; start: string; end: string; subject: string }[] | null;
  results_shown: boolean;
  latest_result: {
    term: string;
    percent: number;
    grade: string | null;
    rank: number | null;
    subjects: { name: string; percent: number; grade: string | null }[];
  } | null;
  roll_no: number | null;
  branch_name: string | null;
  attendance: {
    present: number;
    absent: number;
    leave: number;
    months: { month: string; present: number; marked: number }[];
    days: { date: string; status: TodayStatus; remark: string | null }[];
  } | null;
  fees: {
    billed_paise: number;
    paid_paise: number;
    pending: { id: number; title: string; due_date: string; balance_paise: number }[];
    payments: { id: number; receipt_no: string; paid_on: string; amount_paise: number }[];
  } | null;
}

export interface DashboardSection {
  id: number;
  label: string;
}

export interface DashboardPayment {
  id: number;
  label: string;
  amount_paise: number;
  /** ISO date */
  date: string;
}

export interface DashboardBranch {
  id: number;
  name: string;
  students: number;
  present_today: number;
  marked_today: number;
  due_paise: number;
}

export interface DashboardAdmission {
  id: number;
  label: string;
  /** ISO date */
  date: string;
}

export interface DashboardAttendanceDay {
  /** ISO date */
  date: string;
  present: number;
  marked: number;
}

export interface DashboardFees {
  billed_paise: number;
  collected_paise: number;
  overdue_paise: number;
}

export interface DashboardClass {
  section_id: number;
  label: string;
  present: number;
  marked: number;
}

export interface DashboardHoliday {
  /** ISO date */
  date: string;
  name: string;
}

export interface DashboardFeeMonth {
  /** "YYYY-MM" */
  month: string;
  amount_paise: number;
}

export interface DashboardActivity {
  id: number;
  /** Audit action name; its label is `audit.act.<action>`. */
  action: string;
  actor_name: string | null;
  /** ISO date and time */
  at: string;
}

export interface DashboardPeriod {
  id: number;
  /** "HH:MM:SS" */
  start: string;
  end: string;
  subject: string;
  section: string;
}

export interface DashboardHomework {
  id: number;
  title: string;
  subject: string;
  section: string;
  /** ISO date */
  due: string;
}

export interface ViewablePerson {
  id: number;
  name: string;
  branch_name: string | null;
}

/** Home page data for the signed-in role. A list that is `null` does not apply to the role; `[]` means empty. */
export interface DashboardData {
  role: string;
  stats: DashboardStat[];
  children: DashboardChild[] | null;
  sections_to_mark: DashboardSection[] | null;
  recent_payments: DashboardPayment[] | null;
  branches: DashboardBranch[] | null;
  recent_admissions: DashboardAdmission[] | null;
  attendance_trend: DashboardAttendanceDay[] | null;
  fee_summary: DashboardFees | null;
  attention: DashboardStat[] | null;
  class_attendance: DashboardClass[] | null;
  holidays: DashboardHoliday[] | null;
  fee_months: DashboardFeeMonth[] | null;
  activity: DashboardActivity[] | null;
  periods: DashboardPeriod[] | null;
  homework: DashboardHomework[] | null;
}

@Injectable({ providedIn: 'root' })
export class DashboardApi {
  private readonly http = inject(HttpClient);

  /** The own dashboard, or with `view` that of someone lower in the school (read-only). */
  /** One's own summary, another person's (`view`), or the owner's for one branch. */
  get(view?: { role: string; userId: number }, branchId?: number): Observable<DashboardData> {
    let params = new HttpParams();
    if (view) params = params.set('view', view.role).set('user_id', view.userId);
    else if (branchId !== undefined) params = params.set('branch_id', branchId);
    return this.http.get<DashboardData>(API, { params });
  }

  people(role: string, q = ''): Observable<ViewablePerson[]> {
    const params = new HttpParams().set('view', role).set('q', q);
    return this.http.get<ViewablePerson[]>(`${API}/people`, { params });
  }
}
