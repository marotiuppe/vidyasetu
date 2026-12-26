import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

const API = '/api/v1/library';

export type CopyStatus = 'available' | 'issued' | 'lost' | 'withdrawn';
/** Statuses a manager may set by hand. An issued copy changes only through a return. */
export type CopyStatusSetting = 'available' | 'withdrawn' | 'lost';
export type LoanFilter = 'open' | 'overdue' | 'returned' | 'fines';

/** One title in a branch's catalogue. Counts exclude withdrawn and lost copies. */
export interface Book {
  id: number;
  branch_id: number;
  branch_name: string;
  title: string;
  author: string | null;
  isbn: string | null;
  category: string | null;
  publisher: string | null;
  shelf: string | null;
  is_active: boolean;
  total_copies: number;
  available_copies: number;
}

export interface LibraryCopy {
  id: number;
  accession_no: string;
  status: CopyStatus;
}

/** Book with its copies. Portal users, teachers and accountants get an empty `copies` list. */
export interface BookDetail extends Book {
  copies: LibraryCopy[];
}

export interface BookPage {
  items: Book[];
  total: number;
  page: number;
  page_size: number;
}

export interface BookFilters {
  q?: string;
  category?: string;
  /** School-wide accounts only: limit the list to one branch. */
  branchId?: number | null;
}

export interface BookInput {
  title: string;
  author?: string | null;
  isbn?: string | null;
  category?: string | null;
  publisher?: string | null;
  shelf?: string | null;
  /** Required for school-wide accounts; branch-level users send none. */
  branch_id?: number | null;
  accession_nos: string[];
}

export interface BookPatch {
  title?: string;
  author?: string | null;
  isbn?: string | null;
  category?: string | null;
  publisher?: string | null;
  shelf?: string | null;
  is_active?: boolean;
}

/** A student or staff member who may borrow a copy of the book. Exactly one of the two ids is set. */
export interface Borrower {
  student_id: number | null;
  user_id: number | null;
  name: string;
  /** Admission number for students, the role for staff. */
  detail: string;
  open_loans: number;
}

/** One loan. Nobody but managers sees who borrowed a copy, except the borrower's own family. */
export interface Loan {
  id: number;
  book_id: number;
  title: string;
  accession_no: string;
  borrower_name: string;
  borrower_detail: string;
  issued_on: string;
  due_on: string;
  returned_on: string | null;
  outcome: 'returned' | 'lost' | null;
  fine_paise: number;
  fine_paid_on: string | null;
  /** Days past the due date for an open loan; 0 when not overdue. */
  overdue_days: number;
}

export interface LoanPage {
  items: Loan[];
  total: number;
  page: number;
  page_size: number;
}

export interface LoanFilters {
  status: LoanFilter;
  q?: string;
}

export interface LoanIssue {
  copy_id: number;
  student_id?: number | null;
  user_id?: number | null;
  due_on?: string | null;
}

export interface LoanReturn {
  lost?: boolean;
  /** Only sent for a lost book: the fine charged, in paise. */
  fine_paise?: number;
}

/** Loan rules of the school or branch (from the settings). fine_per_day_paise 0 means no fines. */
export interface LoanRules {
  loan_days: number;
  max_loans: number;
  fine_per_day_paise: number;
}

/** Typed client for the library. The server scopes every call to the user's school and branch. */
@Injectable({ providedIn: 'root' })
export class LibraryApi {
  private readonly http = inject(HttpClient);

  books(filters: BookFilters, page: number, pageSize: number): Observable<BookPage> {
    let params = new HttpParams().set('page', page).set('page_size', pageSize);
    if (filters.q?.trim()) params = params.set('q', filters.q.trim());
    if (filters.category?.trim()) params = params.set('category', filters.category.trim());
    if (filters.branchId) params = params.set('branch_id', filters.branchId);
    return this.http.get<BookPage>(`${API}/books`, { params });
  }

  book(id: number): Observable<BookDetail> {
    return this.http.get<BookDetail>(`${API}/books/${id}`);
  }

  createBook(body: BookInput): Observable<BookDetail> {
    return this.http.post<BookDetail>(`${API}/books`, body);
  }

  updateBook(id: number, patch: BookPatch): Observable<BookDetail> {
    return this.http.patch<BookDetail>(`${API}/books/${id}`, patch);
  }

  addCopies(bookId: number, accessionNos: string[]): Observable<BookDetail> {
    return this.http.post<BookDetail>(`${API}/books/${bookId}/copies`, {
      accession_nos: accessionNos,
    });
  }

  setCopyStatus(copyId: number, status: CopyStatusSetting): Observable<BookDetail> {
    return this.http.patch<BookDetail>(`${API}/copies/${copyId}`, { status });
  }

  borrowers(bookId: number, q: string): Observable<Borrower[]> {
    const params = new HttpParams().set('book_id', bookId).set('q', q.trim());
    return this.http.get<Borrower[]>(`${API}/borrowers`, { params });
  }

  loans(filters: LoanFilters, page: number, pageSize: number): Observable<LoanPage> {
    let params = new HttpParams()
      .set('status', filters.status)
      .set('page', page)
      .set('page_size', pageSize);
    if (filters.q?.trim()) params = params.set('q', filters.q.trim());
    return this.http.get<LoanPage>(`${API}/loans`, { params });
  }

  issue(body: LoanIssue): Observable<Loan> {
    return this.http.post<Loan>(`${API}/loans`, body);
  }

  returnLoan(id: number, body: LoanReturn): Observable<Loan> {
    return this.http.post<Loan>(`${API}/loans/${id}/return`, body);
  }

  markFinePaid(id: number): Observable<Loan> {
    return this.http.post<Loan>(`${API}/loans/${id}/fine-paid`, {});
  }

  myLoans(): Observable<Loan[]> {
    return this.http.get<Loan[]>(`${API}/loans/mine`);
  }

  rules(): Observable<LoanRules> {
    return this.http.get<LoanRules>(`${API}/rules`);
  }
}
