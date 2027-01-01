import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Subscription } from 'rxjs';

import {
  AdmissionLead,
  AdmissionLeadsApi,
  LEAD_STATUSES,
  LeadStatus,
} from '../../core/api/admission-assistant.api';
import { apiErrorMessage, placeServerErrors } from '../../core/api/api-error';
import { AuthService } from '../../core/auth/auth.service';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { Drawer } from '../../core/ui/drawer';
import { Icon } from '../../core/ui/icon';
import { AdmissionSubnav } from './admission-subnav';

const PAGE_SIZE = 25;
const MAX_NOTE = 500;

/** Badge colour for each enquiry status. */
const BADGE: Record<LeadStatus, string> = {
  new: 'badge-warn',
  contacted: '',
  visit_scheduled: 'badge-success',
  visited: 'badge-success',
  admitted: 'badge-success',
  closed: 'badge-muted',
};

/** Enquiries from the admission chat: list, status filter, and a side panel to act on one. */
@Component({
  selector: 'sms-lead-list',
  imports: [ReactiveFormsModule, Drawer, Icon, AdmissionSubnav],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './lead-list.html',
  styleUrl: './lead-list.css',
})
export class LeadList {
  private readonly api = inject(AdmissionLeadsApi);
  private readonly auth = inject(AuthService);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  protected readonly statuses = LEAD_STATUSES;
  /** A school owner sees every branch, so the branch name is shown for each enquiry. */
  protected readonly canPickBranch = this.auth.user()?.branch_id == null;
  protected readonly formatDate = formatDate;
  protected readonly lang = this.i18n.lang;

  protected readonly status = signal<LeadStatus | ''>('');
  protected readonly page = signal(1);
  protected readonly items = signal<AdmissionLead[]>([]);
  protected readonly total = signal(0);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly from = computed(() =>
    this.total() ? (this.page() - 1) * PAGE_SIZE + 1 : 0,
  );
  protected readonly to = computed(() => Math.min(this.page() * PAGE_SIZE, this.total()));

  /** The enquiry open in the side panel, or null. */
  protected readonly selected = signal<AdmissionLead | null>(null);
  protected readonly saving = signal(false);
  protected readonly saveError = signal<string | null>(null);
  protected readonly saved = signal(false);

  protected readonly form = this.fb.group({
    lead_status: ['new' as LeadStatus],
    preferred_visit_date: [''],
    note: ['', [Validators.maxLength(MAX_NOTE)]],
  });

  private sub: Subscription | null = null;

  constructor() {
    inject(DestroyRef).onDestroy(() => this.sub?.unsubscribe());
    this.load();
  }

  protected setStatus(e: Event): void {
    this.status.set((e.target as HTMLSelectElement).value as LeadStatus | '');
    this.page.set(1);
    this.load();
  }

  protected prev(): void {
    if (this.page() <= 1) return;
    this.page.update((p) => p - 1);
    this.load();
  }

  protected next(): void {
    if (this.to() >= this.total()) return;
    this.page.update((p) => p + 1);
    this.load();
  }

  protected open(lead: AdmissionLead): void {
    this.saved.set(false);
    this.saveError.set(null);
    this.form.reset({
      lead_status: lead.lead_status,
      preferred_visit_date: lead.preferred_visit_date ?? '',
      note: lead.note ?? '',
    });
    this.selected.set(lead);
  }

  protected closeLead(): void {
    this.selected.set(null);
  }

  protected save(): void {
    const lead = this.selected();
    if (!lead || this.saving()) return;
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const v = this.form.getRawValue();
    this.saving.set(true);
    this.saveError.set(null);
    this.saved.set(false);
    this.api
      .update(lead.id, {
        lead_status: v.lead_status,
        preferred_visit_date: v.preferred_visit_date || null,
        note: v.note.trim() || null,
      })
      .subscribe({
        next: (updated) => {
          this.saving.set(false);
          this.saved.set(true);
          this.selected.set(updated);
          this.items.update((list) => list.map((i) => (i.id === updated.id ? updated : i)));
        },
        error: (err: unknown) => {
          this.saving.set(false);
          this.saveError.set(placeServerErrors(this.form, err) ?? apiErrorMessage(err));
        },
      });
  }

  protected badge(status: LeadStatus): string {
    return BADGE[status];
  }

  protected statusKey(status: LeadStatus): string {
    return `assistant.leadStatus.${status}`;
  }

  /** A `tel:` link with only digits and a leading plus, so dialers accept it. */
  protected telHref(phone: string): string {
    return `tel:${phone.replace(/[^0-9+]/g, '')}`;
  }

  private load(): void {
    this.sub?.unsubscribe();
    this.loading.set(true);
    this.error.set(null);
    this.sub = this.api.list(this.status(), this.page(), PAGE_SIZE).subscribe({
      next: (res) => {
        this.items.set(res.items);
        this.total.set(res.total);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.error.set(apiErrorMessage(err));
        this.loading.set(false);
      },
    });
  }
}
