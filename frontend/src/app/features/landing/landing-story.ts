import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { Icon } from '../../core/ui/icon';
import { scrollToId } from './scroll';
import { Viewer, Zoom } from './viewer';
import { I18n } from '../../core/i18n/i18n';

@Component({
  selector: 'sms-landing-story',
  imports: [Icon, Zoom],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './landing-story.html',
  styleUrl: './landing-story.css',
})
export class LandingStory {
  protected readonly i18n = inject(I18n);
  private readonly viewer = inject(Viewer);

  protected playTour(): void {
    this.viewer.playTour(this.i18n.lang(), this.i18n.t('public.lp.viewer.tour'));
  }

  protected goTo(event: Event, id: string): void {
    scrollToId(event, id);
  }
}
