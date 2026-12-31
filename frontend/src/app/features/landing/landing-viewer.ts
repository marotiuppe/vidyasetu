import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  effect,
  inject,
  viewChild,
} from '@angular/core';

import { I18n } from '../../core/i18n/i18n';
import { Icon } from '../../core/ui/icon';
import { Viewer } from './viewer';

/** Full screen dialog for a screenshot or the tour video. */
@Component({
  selector: 'sms-landing-viewer',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './landing-viewer.html',
  styleUrl: './landing-viewer.css',
})
export class LandingViewer {
  protected readonly viewer = inject(Viewer);
  protected readonly i18n = inject(I18n);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');

  constructor() {
    effect(() => {
      const el = this.dialog().nativeElement;
      if (!this.viewer.item()) {
        if (el.open) el.close();
        return;
      }
      // After the content is rendered, so the close button can take focus.
      queueMicrotask(() => {
        if (!el.open && this.viewer.item()) el.showModal();
      });
    });
  }

  protected arrow(event: Event, by: 1 | -1): void {
    // In the video the arrow keys keep their own job of seeking.
    if (this.viewer.item()?.kind !== 'image') return;
    event.preventDefault();
    this.viewer.step(by);
  }

  /** A click on the dark area around the picture closes it. */
  protected backdrop(event: MouseEvent): void {
    if (event.target === this.dialog().nativeElement) this.viewer.close();
  }
}
