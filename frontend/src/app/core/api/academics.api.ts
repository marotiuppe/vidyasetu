import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';

const API = '/api/v1';

export interface Branch {
  id: number;
  school_id: number;
  name: string;
  code: string;
  is_active: boolean;
}

export interface AcademicYear {
  id: number;
  name: string;
  start_date: string;
  end_date: string;
  is_current: boolean;
}

export interface SchoolClass {
  id: number;
  branch_id: number;
  name: string;
  level: number;
}

export interface Section {
  id: number;
  branch_id: number;
  class_id: number;
  name: string;
}

@Injectable({ providedIn: 'root' })
export class AcademicsApi {
  private readonly http = inject(HttpClient);

  branches(): Observable<Branch[]> {
    return this.http.get<Branch[]>(`${API}/branches`);
  }

  /** For pickers: a deactivated branch takes nothing new. */
  activeBranches(): Observable<Branch[]> {
    return this.branches().pipe(map((list) => list.filter((b) => b.is_active)));
  }

  years(): Observable<AcademicYear[]> {
    return this.http.get<AcademicYear[]>(`${API}/academic-years`);
  }

  createYear(body: Omit<AcademicYear, 'id'>): Observable<AcademicYear> {
    return this.http.post<AcademicYear>(`${API}/academic-years`, body);
  }

  makeYearCurrent(id: number): Observable<AcademicYear> {
    return this.http.patch<AcademicYear>(`${API}/academic-years/${id}`, { is_current: true });
  }

  updateYear(
    id: number,
    body: { name: string; start_date: string; end_date: string },
  ): Observable<AcademicYear> {
    return this.http.patch<AcademicYear>(`${API}/academic-years/${id}`, body);
  }

  updateClass(id: number, body: { name: string; level: number }): Observable<SchoolClass> {
    return this.http.patch<SchoolClass>(`${API}/classes/${id}`, body);
  }

  updateSection(id: number, body: { name: string }): Observable<Section> {
    return this.http.patch<Section>(`${API}/sections/${id}`, body);
  }

  remove(kind: 'academic-years' | 'classes' | 'sections', id: number): Observable<void> {
    return this.http.delete<void>(`${API}/${kind}/${id}`);
  }

  classes(): Observable<SchoolClass[]> {
    return this.http.get<SchoolClass[]>(`${API}/classes`);
  }

  createClass(body: {
    name: string;
    level: number;
    branch_id: number | null;
  }): Observable<SchoolClass> {
    return this.http.post<SchoolClass>(`${API}/classes`, body);
  }

  sections(): Observable<Section[]> {
    return this.http.get<Section[]>(`${API}/sections`);
  }

  createSection(body: { class_id: number; name: string }): Observable<Section> {
    return this.http.post<Section>(`${API}/sections`, body);
  }
}
