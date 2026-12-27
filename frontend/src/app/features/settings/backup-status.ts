import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  effect,
  inject,
  input,
  signal,
  untracked,
} from '@angular/core';

import { apiErrorMessage } from '../../core/api/api-error';
import { BackupRun, BackupStatus, BackupsApi } from '../../core/api/backups.api';
import { I18n } from '../../core/i18n/i18n';
import { formatDateTime } from '../../core/ui/dates';

const POLL_MS = 5000;

/** Last backup, recent history and "Back up now", shown under the platform settings. */
@Component({
  selector: 'sms-backup-status',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './backup-status.html',
  styleUrl: './backup-status.css',
})
export class BackupStatusCard {
  private readonly api = inject(BackupsApi);
  protected readonly i18n = inject(I18n);

  /** The "Automatic backups" switch; the card reloads when it changes. */
  readonly enabled = input.required<boolean>();

  protected readonly status = signal<BackupStatus | null>(null);
  protected readonly error = signal<string | null>(null);
  protected readonly starting = signal(false);

  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor() {
    effect(() => {
      this.enabled();
      untracked(() => this.load());
    });
    inject(DestroyRef).onDestroy(() => clearTimeout(this.timer));
  }

  protected run(): void {
    this.starting.set(true);
    this.error.set(null);
    this.api.run().subscribe({
      next: (status) => {
        this.starting.set(false);
        this.show(status);
      },
      error: (err: unknown) => {
        this.starting.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  protected when(run: BackupRun): string {
    return formatDateTime(run.started_at, this.i18n.lang());
  }

  protected size(bytes: number | null): string {
    if (bytes === null) return '—';
    return bytes < 1024 * 1024
      ? `${Math.max(1, Math.round(bytes / 1024))} KB`
      : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  private load(): void {
    this.api.status().subscribe({
      next: (status) => this.show(status),
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });
  }

  private show(status: BackupStatus): void {
    clearTimeout(this.timer);
    this.status.set(status);
    if (status.running) this.timer = setTimeout(() => this.load(), POLL_MS);
  }
}
