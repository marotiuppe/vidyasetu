import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  untracked,
} from '@angular/core';
import { RouterOutlet } from '@angular/router';

import { LegalService } from '../../core/api/legal.service';
import { SchoolService } from '../../core/api/school.service';

/** The legal pages inside the signed-in app, filled with the details of the user's own school. */
@Component({
  selector: 'sms-legal-in-app',
  imports: [RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    .legal-page {
      max-width: 860px;
    }
  `,
  template: `
    <section class="card legal-page">
      <router-outlet />
    </section>
  `,
})
export class LegalInApp {
  private readonly legal = inject(LegalService);
  private readonly school = inject(SchoolService);
  private readonly code = computed(() => this.school.code());

  constructor() {
    effect(() => {
      const code = this.code();
      untracked(() => this.legal.load(code));
    });
  }
}
