import { Injectable, inject, signal } from '@angular/core';

import { AuthService } from '../auth/auth.service';
import { AlertsApi } from './alerts.api';

/** Shared unread-alerts count (sidebar badge). Only parents and students have an inbox. */
@Injectable({ providedIn: 'root' })
export class AlertsService {
  private readonly api = inject(AlertsApi);
  private readonly auth = inject(AuthService);

  readonly unread = signal(0);

  enabled(): boolean {
    return this.auth.hasRole('parent', 'student');
  }

  refresh(): void {
    if (!this.enabled()) {
      this.unread.set(0);
      return;
    }
    this.api.unreadCount().subscribe({
      next: (r) => this.unread.set(r.unread),
      error: () => undefined,
    });
  }
}
