import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { AbstractControl, NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Subscription } from 'rxjs';

import { AcademicsApi, Branch } from '../../core/api/academics.api';
import {
  ASSISTANT_LANGUAGES,
  AdmissionFaq,
  AdmissionFaqsApi,
  AssistantLanguage,
  FaqInput,
} from '../../core/api/admission-assistant.api';
import { apiErrorMessage, placeServerErrors } from '../../core/api/api-error';
import { AuthService } from '../../core/auth/auth.service';
import { Confirm } from '../../core/ui/confirm';
import { I18n } from '../../core/i18n/i18n';
import { Drawer } from '../../core/ui/drawer';
import { Icon } from '../../core/ui/icon';
import { AdmissionSubnav } from './admission-subnav';

const MAX_QUESTION = 300;
const MAX_ANSWER = 2000;
const MAX_KEYWORDS = 300;
const MAX_ORDER = 999;

/** The answer being edited: `id` is null while a new answer is being written. */
interface Editing {
  id: number | null;
}

/**
 * Questions and answers the admission chat uses. Owner and management write; branch users see
 * their own branch's answers and the all-branch ones; clerks and headmasters only read.
 */
@Component({
  selector: 'sms-faq-list',
  imports: [ReactiveFormsModule, Drawer, Icon, AdmissionSubnav],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './faq-list.html',
  styleUrl: './faq-list.css',
})
export class FaqList {
  private readonly api = inject(AdmissionFaqsApi);
  private readonly academics = inject(AcademicsApi);
  private readonly auth = inject(AuthService);
  private readonly confirm = inject(Confirm);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  private readonly role = this.auth.user()?.role;
  /** Only the school owner sees every branch and may write answers for all of them. */
  protected readonly owner = this.role === 'school_owner';
  protected readonly canWrite = this.owner || this.role === 'management';
  private readonly myBranch = this.auth.user()?.branch_id ?? null;
  protected readonly languages = ASSISTANT_LANGUAGES;

  protected readonly branches = signal<Branch[]>([]);
  protected readonly items = signal<AdmissionFaq[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly editing = signal<Editing | null>(null);
  protected readonly saving = signal(false);
  protected readonly saveError = signal<string | null>(null);

  protected readonly form = this.fb.group({
    question: ['', [Validators.required, Validators.maxLength(MAX_QUESTION)]],
    answer: ['', [Validators.required, Validators.maxLength(MAX_ANSWER)]],
    keywords: ['', [Validators.maxLength(MAX_KEYWORDS)]],
    language: ['en' as AssistantLanguage],
    branch_id: [0],
    sort_order: [0, [Validators.min(0), Validators.max(MAX_ORDER)]],
    active: [true],
  });

  private sub: Subscription | null = null;

  constructor() {
    inject(DestroyRef).onDestroy(() => this.sub?.unsubscribe());
    if (this.owner) {
      this.academics.activeBranches().subscribe({
        next: (list) => this.branches.set(list),
        error: () => undefined,
      });
    }
    this.load();
  }

  protected fieldError(control: AbstractControl): string | null {
    if (!control.touched || !control.invalid) return null;
    if (control.hasError('required')) return this.i18n.t('assistant.faqs.form.required');
    const server: unknown = control.getError('server');
    return typeof server === 'string' ? server : this.i18n.t('assistant.faqs.form.invalid');
  }

  /** Whether this user may change the given answer. */
  protected canEdit(faq: AdmissionFaq): boolean {
    if (!this.canWrite) return false;
    return this.owner || (faq.branch_id !== null && faq.branch_id === this.myBranch);
  }

  protected branchLabel(faq: AdmissionFaq): string {
    if (faq.branch_id === null) return this.i18n.t('assistant.faqs.allBranches');
    if (this.owner) {
      const name = this.branches().find((b) => b.id === faq.branch_id)?.name;
      return name ?? this.i18n.t('assistant.faqs.unknownBranch');
    }
    return this.i18n.t('assistant.faqs.thisBranch');
  }

  protected startNew(): void {
    this.saveError.set(null);
    this.form.reset({
      question: '',
      answer: '',
      keywords: '',
      language: this.i18n.lang(),
      branch_id: 0,
      sort_order: 0,
      active: true,
    });
    this.editing.set({ id: null });
  }

  protected startEdit(faq: AdmissionFaq): void {
    this.saveError.set(null);
    this.form.reset({
      question: faq.question,
      answer: faq.answer,
      keywords: faq.keywords ?? '',
      language: faq.language,
      branch_id: faq.branch_id ?? 0,
      sort_order: faq.sort_order,
      active: faq.active,
    });
    this.editing.set({ id: faq.id });
  }

  protected closeEditor(): void {
    this.editing.set(null);
  }

  protected save(): void {
    const draft = this.editing();
    if (!draft || this.saving()) return;
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const v = this.form.getRawValue();
    // Owner picks the branch (0 = all branches); everyone else writes for their own branch.
    const branchId = this.owner ? Number(v.branch_id) || null : this.myBranch;
    const body: FaqInput = {
      question: v.question.trim(),
      answer: v.answer.trim(),
      keywords: v.keywords.trim() || null,
      language: v.language,
      branch_id: branchId,
      sort_order: Number(v.sort_order) || 0,
      active: v.active,
    };
    this.saving.set(true);
    this.saveError.set(null);
    const request =
      draft.id === null ? this.api.create(body) : this.api.update(draft.id, body);
    request.subscribe({
      next: () => {
        this.saving.set(false);
        this.editing.set(null);
        this.load();
      },
      error: (err: unknown) => {
        this.saving.set(false);
        this.saveError.set(placeServerErrors(this.form, err) ?? apiErrorMessage(err));
      },
    });
  }

  protected async remove(faq: AdmissionFaq): Promise<void> {
    const yes = await this.confirm.ask(this.i18n.t('assistant.faqs.deleteConfirm'), 'confirm.delete');
    if (!yes) return;
    this.api.remove(faq.id).subscribe({
      next: () => this.load(),
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });
  }

  private load(): void {
    this.sub?.unsubscribe();
    this.loading.set(true);
    this.error.set(null);
    this.sub = this.api.list().subscribe({
      next: (list) => {
        this.items.set(list);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.error.set(apiErrorMessage(err));
        this.loading.set(false);
      },
    });
  }
}
