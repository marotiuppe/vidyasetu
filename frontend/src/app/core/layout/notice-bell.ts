import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { Router, RouterLink } from '@angular/router';

import { Notice, NoticeCategory, NoticeFilters, NoticesApi } from '../api/notices.api';
import { NoticesService } from '../api/notices.service';
import { I18n } from '../i18n/i18n';
import { Icon, IconName } from '../ui/icon';
import { LOOK } from '../../features/notices/notice-look';
import { relativeDateText } from '../../features/notices/notice-labels';

type Tab = 'all' | 'unread' | 'urgent' | 'event' | 'holiday';

/** The bell in the top bar and the panel of latest notices it opens. */
@Component({
  selector: 'sms-notice-bell',
  imports: [Icon, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './notice-bell.html',
  styleUrl: './notice-bell.css',
  host: {
    '(document:click)': 'open.set(false)',
    '(document:keydown.escape)': 'close()',
    '(click)': '$event.stopPropagation()',
  },
})
export class NoticeBell {
  private readonly api = inject(NoticesApi);
  private readonly shared = inject(NoticesService);
  private readonly router = inject(Router);
  protected readonly i18n = inject(I18n);
  private readonly button = viewChild.required<ElementRef<HTMLButtonElement>>('button');

  protected readonly unread = this.shared.unread;
  protected readonly open = signal(false);
  protected readonly tab = signal<Tab>('all');
  /** `null` while loading. */
  protected readonly items = signal<Notice[] | null>(null);
  protected readonly tabs: { id: Tab; label: string }[] = [
    { id: 'all', label: 'app.bell.all' },
    { id: 'unread', label: 'app.bell.unread' },
    { id: 'urgent', label: 'ops.cat.urgent' },
    { id: 'event', label: 'ops.cat.event' },
    { id: 'holiday', label: 'ops.cat.holiday' },
  ];

  protected toggle(): void {
    this.open.update((open) => !open);
    if (this.open()) this.load('all');
  }

  protected close(): void {
    if (!this.open()) return;
    this.open.set(false);
    this.button().nativeElement.focus();
  }

  protected load(tab: Tab): void {
    this.tab.set(tab);
    this.items.set(null);
    const filters: NoticeFilters = { page_size: 5 };
    if (tab === 'unread') filters.unread_only = true;
    else if (tab !== 'all') filters.category = tab;
    this.api.list(filters).subscribe({
      // A slow answer for a tab the user has already left is dropped.
      next: (page) => this.tab() === tab && this.items.set(page.items),
      error: () => this.tab() === tab && this.items.set([]),
    });
  }

  protected look(category: NoticeCategory): { icon: IconName; tone: string } {
    return LOOK[category] ?? LOOK.general;
  }

  protected when(value: string): string {
    return relativeDateText(value, this.i18n.t, this.i18n.lang());
  }

  protected read(n: Notice): void {
    this.open.set(false);
    if (!n.is_read) {
      this.api.markRead(n.id).subscribe(() => this.shared.refresh());
    }
    void this.router.navigateByUrl('/notices');
  }

  protected readAll(): void {
    this.api.markAllRead().subscribe(() => {
      this.shared.refresh();
      this.load(this.tab());
    });
  }
}
