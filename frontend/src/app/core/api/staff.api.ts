import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';

import { Role } from '../auth/auth.models';
import { saveBlob } from '../ui/download';

const API = '/api/v1';

export type LeaveStatus = 'pending' | 'approved' | 'rejected' | 'cancelled';
export type LeaveScope = 'mine' | 'approvals';
export type SalaryKind = 'earning' | 'deduction';
export type PaymentMode = 'cash' | 'upi' | 'bank' | 'cheque';
/** A payroll run's status; a payslip carries its run's status. */
export type RunStatus = 'draft' | 'finalised';

export const LEAVE_STATUSES: LeaveStatus[] = ['pending', 'approved', 'rejected', 'cancelled'];
export const SALARY_KINDS: SalaryKind[] = ['earning', 'deduction'];
export const PAYMENT_MODES: PaymentMode[] = ['cash', 'upi', 'bank', 'cheque'];

export interface StaffPage<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

/** A staff member's directory record (the user plus the staff profile). */
export interface StaffMember {
  user_id: number;
  full_name: string;
  username: string;
  role: Role;
  branch_id: number | null;
  branch_name: string | null;
  phone: string | null;
  employee_code: string | null;
  designation: string | null;
  department: string | null;
  joining_date: string | null;
  leaving_date: string | null;
  qualification: string | null;
  date_of_birth: string | null;
  address: string | null;
  emergency_contact: string | null;
}

/** Editable profile fields (PUT /staff/{user_id}/profile). Empty fields are sent as null. */
export interface StaffProfileInput {
  employee_code: string | null;
  designation: string | null;
  department: string | null;
  joining_date: string | null;
  leaving_date: string | null;
  qualification: string | null;
  date_of_birth: string | null;
  address: string | null;
  emergency_contact: string | null;
}

export interface LeaveType {
  id: number;
  name: string;
  days_per_year: number;
  is_paid: boolean;
  is_active: boolean;
}

export interface LeaveTypeInput {
  name: string;
  days_per_year: number;
  is_paid: boolean;
  is_active: boolean;
}

/** Balances are in half days: 2 is one day. */
export interface LeaveBalance {
  leave_type_id: number;
  name: string;
  is_paid: boolean;
  total_half_days: number;
  used_half_days: number;
  remaining_half_days: number;
}

export interface LeaveRequest {
  id: number;
  user_id: number;
  full_name: string;
  leave_type_id: number;
  leave_type_name: string;
  from_date: string;
  to_date: string;
  half_day: boolean;
  /** Length in half days (2 = one day). */
  half_days: number;
  reason: string | null;
  status: LeaveStatus;
  decision_note: string | null;
  can_decide: boolean;
  can_cancel: boolean;
}

export interface LeaveApplyInput {
  leave_type_id: number;
  from_date: string;
  to_date: string;
  half_day: boolean;
  reason: string | null;
}

export interface SalaryLine {
  name: string;
  kind: SalaryKind;
  amount_paise: number;
}

export interface Salary {
  lines: SalaryLine[];
  gross_paise: number;
  deductions_paise: number;
}

export interface PayrollRun {
  id: number;
  branch_id: number;
  branch_name: string;
  year: number;
  month: number;
  status: RunStatus;
  staff_count: number;
  net_total_paise: number;
}

export interface Payslip {
  id: number;
  run_id: number;
  user_id: number;
  full_name: string;
  year: number;
  month: number;
  status: RunStatus;
  gross_paise: number;
  deductions_paise: number;
  /** Half days of pay lost in the month (2 = one day). */
  unpaid_half_days: number;
  loss_of_pay_paise: number;
  net_paise: number;
  /** Snapshot of the salary lines when the run was made. */
  lines: SalaryLine[];
  paid_on: string | null;
  payment_mode: PaymentMode | null;
}

export interface PayrollRunDetail extends PayrollRun {
  payslips: Payslip[];
}

export interface StaffListFilters {
  q?: string;
  branch_id?: number | null;
}

@Injectable({ providedIn: 'root' })
export class StaffApi {
  private readonly http = inject(HttpClient);

  // Directory

  list(
    filters: StaffListFilters,
    page: number,
    pageSize: number,
  ): Observable<StaffPage<StaffMember>> {
    let params = new HttpParams().set('page', page).set('page_size', pageSize);
    if (filters.q?.trim()) params = params.set('q', filters.q.trim());
    if (filters.branch_id) params = params.set('branch_id', filters.branch_id);
    return this.http.get<StaffPage<StaffMember>>(`${API}/staff`, { params });
  }

  member(userId: number): Observable<StaffMember> {
    return this.http.get<StaffMember>(`${API}/staff/${userId}`);
  }

  updateProfile(userId: number, body: StaffProfileInput): Observable<StaffMember> {
    return this.http.put<StaffMember>(`${API}/staff/${userId}/profile`, body);
  }

  // Leave

  leaveTypes(): Observable<LeaveType[]> {
    return this.http.get<LeaveType[]>(`${API}/staff/leave-types`);
  }

  createLeaveType(body: LeaveTypeInput): Observable<LeaveType> {
    return this.http.post<LeaveType>(`${API}/staff/leave-types`, body);
  }

  updateLeaveType(id: number, body: Partial<LeaveTypeInput>): Observable<LeaveType> {
    return this.http.patch<LeaveType>(`${API}/staff/leave-types/${id}`, body);
  }

  balances(): Observable<LeaveBalance[]> {
    return this.http.get<LeaveBalance[]>(`${API}/staff/leave/balances`);
  }

  leave(
    scope: LeaveScope,
    status: LeaveStatus | '',
    page: number,
    pageSize: number,
  ): Observable<StaffPage<LeaveRequest>> {
    let params = new HttpParams().set('scope', scope).set('page', page).set('page_size', pageSize);
    if (status) params = params.set('status', status);
    return this.http.get<StaffPage<LeaveRequest>>(`${API}/staff/leave`, { params });
  }

  applyLeave(body: LeaveApplyInput): Observable<LeaveRequest> {
    return this.http.post<LeaveRequest>(`${API}/staff/leave`, body);
  }

  approveLeave(id: number, note: string | null): Observable<LeaveRequest> {
    return this.http.post<LeaveRequest>(`${API}/staff/leave/${id}/approve`, { note });
  }

  rejectLeave(id: number, note: string | null): Observable<LeaveRequest> {
    return this.http.post<LeaveRequest>(`${API}/staff/leave/${id}/reject`, { note });
  }

  cancelLeave(id: number): Observable<LeaveRequest> {
    return this.http.post<LeaveRequest>(`${API}/staff/leave/${id}/cancel`, {});
  }

  // Salary

  salary(userId: number): Observable<Salary> {
    return this.http.get<Salary>(`${API}/staff/${userId}/salary`);
  }

  saveSalary(userId: number, lines: SalaryLine[]): Observable<Salary> {
    return this.http.put<Salary>(`${API}/staff/${userId}/salary`, { lines });
  }

  // Payroll

  runs(): Observable<PayrollRun[]> {
    return this.http.get<PayrollRun[]>(`${API}/staff/payroll/runs`);
  }

  createRun(body: {
    year: number;
    month: number;
    branch_id?: number;
  }): Observable<PayrollRunDetail> {
    return this.http.post<PayrollRunDetail>(`${API}/staff/payroll/runs`, body);
  }

  run(id: number): Observable<PayrollRunDetail> {
    return this.http.get<PayrollRunDetail>(`${API}/staff/payroll/runs/${id}`);
  }

  regenerateRun(id: number): Observable<PayrollRunDetail> {
    return this.http.post<PayrollRunDetail>(`${API}/staff/payroll/runs/${id}/regenerate`, {});
  }

  finaliseRun(id: number): Observable<PayrollRunDetail> {
    return this.http.post<PayrollRunDetail>(`${API}/staff/payroll/runs/${id}/finalise`, {});
  }

  deleteRun(id: number): Observable<void> {
    return this.http.delete<void>(`${API}/staff/payroll/runs/${id}`);
  }

  markPaid(
    payslipId: number,
    body: { paid_on: string; payment_mode: PaymentMode },
  ): Observable<Payslip> {
    return this.http.post<Payslip>(`${API}/staff/payroll/payslips/${payslipId}/paid`, body);
  }

  // Own payslips

  myPayslips(): Observable<Payslip[]> {
    return this.http.get<Payslip[]>(`${API}/staff/payslips/mine`);
  }

  /** Fetch the payslip PDF and save it as payslip-<year>-<month>.pdf. */
  downloadPayslip(slip: Pick<Payslip, 'id' | 'year' | 'month'>): Observable<void> {
    const month = String(slip.month).padStart(2, '0');
    return this.http
      .get(`${API}/staff/payslips/${slip.id}/pdf`, { responseType: 'blob' })
      .pipe(map((blob) => saveBlob(blob, `payslip-${slip.year}-${month}.pdf`)));
  }
}
