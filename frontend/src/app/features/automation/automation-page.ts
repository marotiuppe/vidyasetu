import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  signal,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subject, catchError, of, switchMap, tap } from 'rxjs';

import {
  AUTOMATION_RULE_KEYS,
  AutomationApi,
  AutomationLogItem,
  AutomationLogPage,
  AutomationRule,
  AutomationState,
} from '../../core/api/automation.api';
import { apiErrorMessage } from '../../core/api/api-error';
import { I18n } from '../../core/i18n/i18n';
import { Confirm } from '../../core/ui/confirm';
import { formatDateTime } from '../../core/ui/dates';
import { Icon } from '../../core/ui/icon';

const PAGE_SIZE = 20;

/** Automation Center: automatic alert switches, a manual fee run and the delivery log. */
@Component({
  selector: 'sms-automation-page',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './automation-page.html',
  styleUrl: './automation-page.css',
})
export class AutomationPage {
  private readonly api = inject(AutomationApi);
  private readonly confirm = inject(Confirm);
  private readonly destroyRef = inject(DestroyRef);
  protected readonly i18n = inject(I18n);

  protected readonly eventKeys = AUTOMATION_RULE_KEYS;

  protected readonly state = signal<AutomationState | null>(null);
  protected readonly canEdit = computed(() => this.state()?.can_edit === true);
  protected readonly rules = computed<AutomationRule[]>(() => this.state()?.rules ?? []);
  /** The rule whose switch is being saved, so the others wait. */
  protected readonly saving = signal<string | null>(null);
  protected readonly running = signal(false);
  protected readonly notice = signal<string | null>(null);
  protected readonly error = signal<string | null>(null);

  protected readonly eventType = signal('');
  protected readonly page = signal(1);
  protected readonly log = signal<AutomationLogPage | null>(null);
  protected readonly logLoading = signal(true);
  protected readonly logError = signal<string | null>(null);

  protected readonly total = computed(() => this.log()?.total ?? 0);
  protected readonly from = computed(() => (this.total() ? (this.page() - 1) * PAGE_SIZE + 1 : 0));
  protected readonly to = computed(() => Math.min(this.page() * PAGE_SIZE, this.total()));

  private readonly reloadLog = new Subject<void>();

  constructor() {
    this.loadState();
    this.reloadLog
      .pipe(
        tap(() => {
          this.logLoading.set(true);
          this.logError.set(null);
        }),
        switchMap(() =>
          this.api
            .log({
              event_type: this.eventType() || undefined,
              page: this.page(),
              page_size: PAGE_SIZE,
            })
            .pipe(
              catchError((err: unknown) => {
                this.logError.set(apiErrorMessage(err));
                return of(null);
              }),
            ),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((res) => {
        if (res) this.log.set(res);
        this.logLoading.set(false);
      });
    this.reloadLog.next();
  }

  protected ruleTitle(rule: AutomationRule): string {
    return this.i18n.t(`automation.rule.${rule.key}.title`);
  }

  protected ruleHelp(rule: AutomationRule): string {
    return this.i18n.t(`automation.rule.${rule.key}.help`);
  }

  protected eventLabel(type: string): string {
    const known = (AUTOMATION_RULE_KEYS as readonly string[]).includes(type);
    return this.i18n.t(known ? `alerts.event.${type}` : 'alerts.event.unknown');
  }

  protected dateTime(value: string): string {
    return formatDateTime(value, this.i18n.lang());
  }

  protected recipient(item: AutomationLogItem): string {
    return item.recipient_name ?? this.i18n.t('automation.log.unknownRecipient');
  }

  protected statusText(item: AutomationLogItem): string {
    const key = item.status === 'cancelled' ? 'automation.log.cancelled' : 'automation.log.sent';
    return this.i18n.t(key);
  }

  protected toggle(rule: AutomationRule, event: Event): void {
    const input = event.target as HTMLInputElement;
    const enabled = input.checked;
    this.saving.set(rule.key);
    this.notice.set(null);
    this.error.set(null);
    this.api.setRule(rule.key, enabled).subscribe({
      next: (s) => {
        this.state.set(s);
        this.saving.set(null);
      },
      error: (err: unknown) => {
        // Put the switch back to what the school has saved.
        input.checked = rule.enabled;
        this.saving.set(null);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  protected async runFeeReminders(): Promise<void> {
    if (this.running()) return;
    const ok = await this.confirm.ask(
      this.i18n.t('automation.feeReminders.confirm'),
      'automation.feeReminders.confirmAction',
      false,
    );
    if (!ok) return;
    this.running.set(true);
    this.notice.set(null);
    this.error.set(null);
    this.api.runFeeReminders().subscribe({
      next: (res) => {
        this.running.set(false);
        this.notice.set(
          res.created > 0
            ? this.i18n.t('automation.feeReminders.done', { count: res.created })
            : this.i18n.t('automation.feeReminders.none'),
        );
        this.page.set(1);
        this.reloadLog.next();
      },
      error: (err: unknown) => {
        this.running.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  protected onEventType(event: Event): void {
    this.eventType.set((event.target as HTMLSelectElement).value);
    this.page.set(1);
    this.reloadLog.next();
  }

  protected prev(): void {
    if (this.page() <= 1) return;
    this.page.update((p) => p - 1);
    this.reloadLog.next();
  }

  protected next(): void {
    if (this.to() >= this.total()) return;
    this.page.update((p) => p + 1);
    this.reloadLog.next();
  }

  private loadState(): void {
    this.api
      .get()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (s) => this.state.set(s),
        error: (err: unknown) => this.error.set(apiErrorMessage(err)),
      });
  }
}
