import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

export interface BackupRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  status: 'running' | 'ok' | 'failed';
  trigger: 'schedule' | 'manual';
  size_bytes: number | null;
  rows: number | null;
  error: string | null;
}

export interface BackupStatus {
  configured: boolean;
  /** Names of the server variables still needed. */
  missing: string[];
  enabled: boolean;
  running: boolean;
  retention_days: number;
  last_success: BackupRun | null;
  runs: BackupRun[];
}

/** Platform super admin only. */
@Injectable({ providedIn: 'root' })
export class BackupsApi {
  private readonly http = inject(HttpClient);

  status(): Observable<BackupStatus> {
    return this.http.get<BackupStatus>('/api/v1/backups');
  }

  run(): Observable<BackupStatus> {
    return this.http.post<BackupStatus>('/api/v1/backups/run', {});
  }
}
