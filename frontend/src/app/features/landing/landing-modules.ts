import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { I18n } from '../../core/i18n/i18n';
import { Icon, IconName } from '../../core/ui/icon';
import { Viewer } from './viewer';

const MODULES: { key: string; icon: IconName }[] = [
  { key: 'admissions', icon: 'idcard' },
  { key: 'attendance', icon: 'calendar' },
  { key: 'fees', icon: 'wallet' },
  { key: 'exams', icon: 'chart' },
  { key: 'timetable', icon: 'book' },
  { key: 'notices', icon: 'megaphone' },
  { key: 'staff', icon: 'users' },
  { key: 'office', icon: 'print' },
  { key: 'family', icon: 'phone' },
];

/** What each part of the app does, in three short points. */
@Component({
  selector: 'sms-landing-modules',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './landing-modules.html',
  styleUrl: './landing-modules.css',
})
export class LandingModules {
  protected readonly i18n = inject(I18n);
  private readonly viewer = inject(Viewer);
  protected readonly modules = MODULES;
  protected readonly points = ['a', 'b', 'c'];

  protected playTour(): void {
    this.viewer.playTour(this.i18n.lang(), this.i18n.t('public.lp.viewer.tour'));
  }
}
