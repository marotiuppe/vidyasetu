import { DOCUMENT } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  OnInit,
  afterNextRender,
  computed,
  inject,
  input,
  signal,
  viewChild,
} from '@angular/core';
import {
  AbstractControl,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { RouterLink } from '@angular/router';

import { PublicAdmissionInfo } from '../../../core/api/admissions.api';
import {
  AssistantFaq,
  LeadSubmission,
  PublicAssistantApi,
} from '../../../core/api/admission-assistant.api';
import { apiErrorMessage, placeServerErrors } from '../../../core/api/api-error';
import { I18n } from '../../../core/i18n/i18n';
import { todayIst } from '../../../core/ui/dates';
import { Icon } from '../../../core/ui/icon';
import { PHONE_PATTERN } from '../../students/student-labels';
import { bestMatch, faqsFor } from './assistant-match';

/** Longest question the visitor may type (also the server's limit per stored question). */
const MAX_QUESTION = 300;
/** Most typed questions sent with one enquiry. */
const MAX_QUESTIONS_SENT = 20;
/** How far ahead a campus visit may be booked, in days. */
const VISIT_WINDOW_DAYS = 90;

type Mode = 'chat' | 'form' | 'sent';
type Purpose = 'call' | 'visit';

interface ChatMessage {
  id: number;
  from: 'bot' | 'visitor';
  text: string;
  /** Set on the assistant's "I do not know" reply, which offers the enquiry buttons. */
  noMatch: boolean;
}

/** Adds days to a YYYY-MM-DD date and returns the new date in the same format. */
function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/**
 * Floating admission assistant on the public apply page. Rule-based: it answers from the answers
 * the school wrote, and otherwise takes an enquiry. Nothing is kept on the device.
 */
@Component({
  selector: 'sms-admission-assistant',
  imports: [ReactiveFormsModule, RouterLink, Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './admission-assistant.html',
  styleUrl: './admission-assistant.css',
})
export class AdmissionAssistant implements OnInit {
  readonly code = input.required<string>();
  readonly info = input.required<PublicAdmissionInfo>();

  private readonly api = inject(PublicAssistantApi);
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly injector = inject(Injector);
  private readonly doc = inject(DOCUMENT);
  protected readonly i18n = inject(I18n);

  private readonly launcher = viewChild<ElementRef<HTMLButtonElement>>('launcher');
  private readonly heading = viewChild<ElementRef<HTMLElement>>('heading');
  private readonly modeTitle = viewChild<ElementRef<HTMLElement>>('modeTitle');
  private readonly log = viewChild<ElementRef<HTMLElement>>('log');

  protected readonly today = todayIst();
  protected readonly latestVisit = addDays(this.today, VISIT_WINDOW_DAYS);

  protected readonly enabled = signal(false);
  protected readonly open = signal(false);
  private readonly faqs = signal<AssistantFaq[]>([]);
  /** Questions in the visitor's language; all of them when none is written in it. */
  protected readonly quickQuestions = computed(() => faqsFor(this.i18n.lang(), this.faqs()));

  protected readonly messages = signal<ChatMessage[]>([]);
  protected readonly showFallback = computed(() => this.messages().at(-1)?.noMatch === true);
  protected readonly mode = signal<Mode>('chat');
  protected readonly purpose = signal<Purpose>('call');
  protected readonly draft = signal('');
  protected readonly submitting = signal(false);
  protected readonly submitError = signal<string | null>(null);

  /** Branch picked on the enquiry form (0 = none yet); drives the class list. */
  private readonly pickedBranch = signal(0);
  protected readonly classOptions = computed(() => {
    const b = this.pickedBranch();
    return this.info().classes.filter((c) => c.branch_id === b);
  });

  /** Questions the visitor typed (not the buttons), sent with the enquiry. */
  private typedQuestions: string[] = [];
  private nextId = 1;
  private singleBranch = 0;

  /** Visit dates must fall from today up to the window end (ISO dates compare as text). */
  private readonly visitWindow = (c: AbstractControl): ValidationErrors | null => {
    const v = String(c.value ?? '');
    if (!v) return null;
    return v >= this.today && v <= this.latestVisit ? null : { range: true };
  };

  protected readonly form = this.fb.group({
    parent_name: ['', [Validators.required, Validators.maxLength(200)]],
    phone: ['', [Validators.required, Validators.pattern(PHONE_PATTERN)]],
    student_name: ['', [Validators.maxLength(200)]],
    branch_id: [0],
    class_id: [0],
    preferred_visit_date: ['', [this.visitWindow]],
    consent: [false, Validators.requiredTrue],
    /** Honeypot: hidden from people, filled by bots. Must stay empty. */
    website: [''],
  });

  ngOnInit(): void {
    const info = this.info();
    this.messages.set([
      this.botMessage(this.i18n.t('assistant.greeting', { school: info.school_name })),
    ]);

    if (info.branches.length === 1) {
      this.singleBranch = info.branches[0]?.id ?? 0;
      this.form.controls.branch_id.setValue(this.singleBranch);
      this.pickedBranch.set(this.singleBranch);
    } else if (info.branches.length > 1) {
      this.form.controls.branch_id.addValidators(Validators.min(1));
    }

    this.api.assistant(this.code()).subscribe({
      next: (res) => {
        this.faqs.set(res.faqs);
        this.enabled.set(res.enabled);
      },
      error: () => this.enabled.set(false),
    });
  }

  protected onBranchChange(): void {
    this.pickedBranch.set(Number(this.form.controls.branch_id.value));
    this.form.controls.class_id.setValue(0);
  }

  protected toggle(): void {
    if (this.open()) this.close();
    else this.show();
  }

  protected show(): void {
    this.open.set(true);
    afterNextRender(() => this.heading()?.nativeElement.focus(), { injector: this.injector });
  }

  /** Closes the panel and gives focus back to the button that opened it. */
  protected close(): void {
    this.open.set(false);
    afterNextRender(() => this.launcher()?.nativeElement.focus(), { injector: this.injector });
  }

  protected onDraft(event: Event): void {
    this.draft.set((event.target as HTMLInputElement).value);
  }

  /** A question button: the school's own answer, shown without matching. */
  protected askFaq(faq: AssistantFaq): void {
    this.push(this.visitorMessage(faq.question), this.botMessage(faq.answer));
  }

  /** A typed question: matched against the answers; the reply offers an enquiry when nothing fits. */
  protected askTyped(event: Event): void {
    event.preventDefault();
    const text = this.draft().trim().slice(0, MAX_QUESTION);
    if (!text) return;
    this.draft.set('');
    this.typedQuestions = [...this.typedQuestions, text].slice(-MAX_QUESTIONS_SENT);
    this.push(this.visitorMessage(text));

    const match = bestMatch(text, this.quickQuestions());
    if (match) this.push(this.botMessage(match.answer));
    else this.push(this.botMessage(this.i18n.t('assistant.noMatch'), true));
  }

  /** Opens the enquiry form for a call-back or a campus visit. */
  protected startEnquiry(purpose: Purpose): void {
    this.purpose.set(purpose);
    this.submitError.set(null);
    this.mode.set('form');
    afterNextRender(() => this.modeTitle()?.nativeElement.focus(), { injector: this.injector });
  }

  protected backToChat(): void {
    this.mode.set('chat');
    this.submitError.set(null);
    afterNextRender(() => this.heading()?.nativeElement.focus(), { injector: this.injector });
  }

  /** Goes to the school's own application form on this page. */
  protected applyOnline(): void {
    this.open.set(false);
    const form = this.doc.getElementById('apply-form');
    form?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    form?.querySelector<HTMLElement>('select, input')?.focus({ preventScroll: true });
  }

  protected submitLead(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    if (this.submitting()) return;
    const v = this.form.getRawValue();
    const body: LeadSubmission = {
      parent_name: v.parent_name.trim(),
      student_name: v.student_name.trim() || null,
      phone: v.phone.trim(),
      branch_id: Number(v.branch_id) || null,
      class_id: Number(v.class_id) || null,
      preferred_visit_date: v.preferred_visit_date || null,
      questions: this.typedQuestions,
      consent: true,
      website: v.website,
    };
    this.submitting.set(true);
    this.submitError.set(null);
    this.api.submitLead(this.code(), body).subscribe({
      next: () => {
        this.submitting.set(false);
        this.typedQuestions = [];
        this.resetForm();
        this.mode.set('sent');
        afterNextRender(() => this.modeTitle()?.nativeElement.focus(), {
          injector: this.injector,
        });
      },
      error: (err: unknown) => {
        this.submitting.set(false);
        this.submitError.set(placeServerErrors(this.form, err) ?? apiErrorMessage(err));
      },
    });
  }

  private resetForm(): void {
    this.form.reset({
      parent_name: '',
      phone: '',
      student_name: '',
      branch_id: this.singleBranch,
      class_id: 0,
      preferred_visit_date: '',
      consent: false,
      website: '',
    });
    this.pickedBranch.set(this.singleBranch);
  }

  private botMessage(text: string, noMatch = false): ChatMessage {
    return { id: this.nextId++, from: 'bot', text, noMatch };
  }

  private visitorMessage(text: string): ChatMessage {
    return { id: this.nextId++, from: 'visitor', text, noMatch: false };
  }

  private push(...items: ChatMessage[]): void {
    this.messages.update((list) => [...list, ...items]);
    afterNextRender(
      () => {
        const el = this.log()?.nativeElement;
        if (el) el.scrollTop = el.scrollHeight;
      },
      { injector: this.injector },
    );
  }
}
