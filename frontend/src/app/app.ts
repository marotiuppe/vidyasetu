import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

import { ConfirmDialog } from './core/ui/confirm';

@Component({
  selector: 'sms-root',
  imports: [RouterOutlet, ConfirmDialog],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: '<router-outlet /><sms-confirm-dialog />',
})
export class App {}
