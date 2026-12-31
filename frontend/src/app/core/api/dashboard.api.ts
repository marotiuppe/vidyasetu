import { HttpClient } from '@angular/common/http';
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
}

@Injectable({ providedIn: 'root' })
export class DashboardApi {
  private readonly http = inject(HttpClient);

  get(): Observable<DashboardData> {
    return this.http.get<DashboardData>(API);
  }
}
