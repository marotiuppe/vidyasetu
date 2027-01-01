import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

const API = '/api/v1';

/** Languages the admission chat answers are written in. */
export type AssistantLanguage = 'en' | 'mr';
export const ASSISTANT_LANGUAGES: AssistantLanguage[] = ['en', 'mr'];

/** One question and answer the school wrote for the chat (public shape, no ids of other schools). */
export interface AssistantFaq {
  id: number;
  question: string;
  answer: string;
  keywords: string | null;
  language: AssistantLanguage;
  branch_id: number | null;
}

/** What the public chat gets for one school. `faqs` is empty when the chat is switched off. */
export interface PublicAssistant {
  enabled: boolean;
  faqs: AssistantFaq[];
}

/** Body of a chat enquiry. `website` is a honeypot that must stay empty. */
export interface LeadSubmission {
  parent_name: string;
  student_name: string | null;
  phone: string;
  branch_id: number | null;
  class_id: number | null;
  preferred_visit_date: string | null;
  questions: string[];
  consent: true;
  website: string;
}

export const LEAD_STATUSES = [
  'new',
  'contacted',
  'visit_scheduled',
  'visited',
  'admitted',
  'closed',
] as const;
export type LeadStatus = (typeof LEAD_STATUSES)[number];

/** One chat enquiry as staff see it. `chat_history` holds only the questions the visitor typed. */
export interface AdmissionLead {
  id: number;
  parent_name: string;
  student_name: string | null;
  phone: string;
  branch_id: number | null;
  branch_name: string | null;
  class_id: number | null;
  class_name: string | null;
  preferred_visit_date: string | null;
  lead_status: LeadStatus;
  note: string | null;
  chat_history: string[];
  created_at: string;
}

export interface AdmissionLeadPage {
  items: AdmissionLead[];
  total: number;
  page: number;
  page_size: number;
}

export interface LeadUpdate {
  lead_status?: LeadStatus;
  note?: string | null;
  preferred_visit_date?: string | null;
}

/** A chat answer as staff manage it. */
export interface AdmissionFaq extends AssistantFaq {
  active: boolean;
  sort_order: number;
}

export interface FaqInput {
  question: string;
  answer: string;
  keywords: string | null;
  language: AssistantLanguage;
  branch_id: number | null;
  sort_order: number;
  active: boolean;
}

/** Public, sign-in free calls for the admission chat on the school's apply page. */
@Injectable({ providedIn: 'root' })
export class PublicAssistantApi {
  private readonly http = inject(HttpClient);

  assistant(code: string): Observable<PublicAssistant> {
    return this.http.get<PublicAssistant>(
      `${API}/public/schools/${encodeURIComponent(code)}/assistant`,
    );
  }

  submitLead(code: string, body: LeadSubmission): Observable<{ reference: string }> {
    return this.http.post<{ reference: string }>(
      `${API}/public/schools/${encodeURIComponent(code)}/leads`,
      body,
    );
  }
}

/** Staff calls for enquiries from the chat. */
@Injectable({ providedIn: 'root' })
export class AdmissionLeadsApi {
  private readonly http = inject(HttpClient);

  list(status: LeadStatus | '', page: number, pageSize: number): Observable<AdmissionLeadPage> {
    let params = new HttpParams().set('page', page).set('page_size', pageSize);
    if (status) params = params.set('status', status);
    return this.http.get<AdmissionLeadPage>(`${API}/admissions/leads`, { params });
  }

  update(id: number, body: LeadUpdate): Observable<AdmissionLead> {
    return this.http.patch<AdmissionLead>(`${API}/admissions/leads/${id}`, body);
  }
}

/** Staff calls for the chat answers (questions and answers the chat uses). */
@Injectable({ providedIn: 'root' })
export class AdmissionFaqsApi {
  private readonly http = inject(HttpClient);

  list(): Observable<AdmissionFaq[]> {
    return this.http.get<AdmissionFaq[]>(`${API}/admissions/faqs`);
  }

  create(body: FaqInput): Observable<AdmissionFaq> {
    return this.http.post<AdmissionFaq>(`${API}/admissions/faqs`, body);
  }

  update(id: number, body: Partial<FaqInput>): Observable<AdmissionFaq> {
    return this.http.patch<AdmissionFaq>(`${API}/admissions/faqs/${id}`, body);
  }

  remove(id: number): Observable<void> {
    return this.http.delete<void>(`${API}/admissions/faqs/${id}`);
  }
}
