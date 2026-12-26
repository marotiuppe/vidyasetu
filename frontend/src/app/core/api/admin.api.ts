import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { Role, User } from '../auth/auth.models';
import { Branch } from './academics.api';

const API = '/api/v1';

export type { Branch };

export interface School {
  id: number;
  name: string;
  code: string;
  board: string;
  is_active: boolean;
  logo_url: string | null;
  /** Wrong passwords allowed before the account is locked (3 to 10). */
  login_max_attempts: number;
  /** How long a locked account stays locked, in minutes (5 to 1440). */
  login_lockout_minutes: number;
}

export interface NewSchool {
  name: string;
  code: string;
  board: string;
  owner_username: string;
  owner_email: string;
  owner_full_name: string;
  owner_password: string;
}

export interface NewUser {
  username: string;
  email?: string | null;
  full_name: string;
  phone?: string | null;
  password: string;
  role: Role;
  school_id?: number | null;
  branch_id?: number | null;
}

/** Fields a school owner can change on their own school. */
export interface SchoolUpdate {
  name?: string;
  board?: string;
  login_max_attempts?: number;
  login_lockout_minutes?: number;
}

export interface UserFilters {
  q?: string;
  role?: Role | '';
}

/** Typed client for the admin console: schools, branches, users and own password. */
@Injectable({ providedIn: 'root' })
export class AdminApi {
  private readonly http = inject(HttpClient);

  schools(): Observable<School[]> {
    return this.http.get<School[]>(`${API}/schools`);
  }

  createSchool(body: NewSchool): Observable<School> {
    return this.http.post<School>(`${API}/schools`, body);
  }

  updateSchool(
    id: number,
    body: { name?: string; board?: string; is_active?: boolean },
  ): Observable<School> {
    return this.http.patch<School>(`${API}/schools/${id}`, body);
  }

  /** Send the image bytes as the raw body; the server re-encodes it. */
  /** Platform admin: one new password for every account of a school. */
  resetSchoolPasswords(
    id: number,
    body: { new_password: string; confirm_code: string },
  ): Observable<{ accounts: number }> {
    return this.http.post<{ accounts: number }>(`${API}/schools/${id}/reset-passwords`, body);
  }

  uploadLogo(id: number, file: File): Observable<School> {
    return this.http.put<School>(`${API}/schools/${id}/logo`, file, {
      headers: { 'Content-Type': file.type },
    });
  }

  removeLogo(id: number): Observable<void> {
    return this.http.delete<void>(`${API}/schools/${id}/logo`);
  }

  mySchool(): Observable<School> {
    return this.http.get<School>(`${API}/schools/me`);
  }

  updateMySchool(body: SchoolUpdate): Observable<School> {
    return this.http.patch<School>(`${API}/schools/me`, body);
  }

  branches(): Observable<Branch[]> {
    return this.http.get<Branch[]>(`${API}/branches`);
  }

  createBranch(body: {
    name: string;
    code: string;
    school_id?: number | null;
  }): Observable<Branch> {
    return this.http.post<Branch>(`${API}/branches`, body);
  }

  updateBranch(id: number, body: { name?: string; is_active?: boolean }): Observable<Branch> {
    return this.http.patch<Branch>(`${API}/branches/${id}`, body);
  }

  users(filters: UserFilters = {}): Observable<User[]> {
    let params = new HttpParams();
    if (filters.q?.trim()) params = params.set('q', filters.q.trim());
    if (filters.role) params = params.set('role', filters.role);
    return this.http.get<User[]>(`${API}/users`, { params });
  }

  createUser(body: NewUser): Observable<User> {
    return this.http.post<User>(`${API}/users`, body);
  }

  updateUser(
    id: number,
    body: { full_name?: string; email?: string | null; phone?: string | null; is_active?: boolean },
  ): Observable<User> {
    return this.http.patch<User>(`${API}/users/${id}`, body);
  }

  /** Clear a sign-in lock caused by too many wrong passwords. */
  unlockUser(id: number): Observable<void> {
    return this.http.post<void>(`${API}/users/${id}/unlock`, {});
  }

  resetPassword(id: number, newPassword: string): Observable<void> {
    return this.http.post<void>(`${API}/users/${id}/reset-password`, { new_password: newPassword });
  }

  changePassword(currentPassword: string, newPassword: string): Observable<void> {
    return this.http.post<void>(`${API}/auth/change-password`, {
      current_password: currentPassword,
      new_password: newPassword,
    });
  }
}
