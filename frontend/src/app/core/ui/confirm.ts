import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injectable,
  effect,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationStart, Router } from '@angular/router';

import { I18n } from '../i18n/i18n';

interface Question {
  message: string;
  /** i18n key of the button that goes ahead. */
  action: string;
  /** Marks actions that delete or lose something. */
  danger: boolean;
  resolve: (yes: boolean) => void;
}

/** Asks "are you sure?" in the app's own dialog. Resolves to false on Cancel or Esc. */
@Injectable({ providedIn: 'root' })
export class Confirm {
  private readonly current = signal<Question | null>(null);
  readonly question = this.current.asReadonly();

  ask(message: string, action: string, danger = true): Promise<boolean> {
    this.answer(false);
    return new Promise((resolve) => this.current.set({ message, action, danger, resolve }));
  }

  answer(yes: boolean): void {
    const question = this.current();
    if (!question) return;
    this.current.set(null);
    question.resolve(yes);
  }
}

/** The dialog behind `Confirm`; placed once, in the root component. */
@Component({
  selector: 'sms-confirm-dialog',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <dialog #dialog aria-labelledby="confirm-message" (cancel)="onCancel($event)">
      @if (confirm.question(); as q) {
        <p id="confirm-message">{{ q.message }}</p>
        <div class="actions">
          <!-- First in the dialog, so it has focus on opening and Enter does nothing harmful. -->
          <button type="button" class="btn btn-ghost" (click)="confirm.answer(false)">
            {{ i18n.t('confirm.cancel') }}
          </button>
          <button
            type="button"
            class="btn"
            [class.btn-danger]="q.danger"
            [class.btn-primary]="!q.danger"
            (click)="confirm.answer(true)"
          >
            {{ i18n.t(q.action) }}
          </button>
        </div>
      }
    </dialog>
  `,
  styles: `
    dialog {
      width: min(420px, calc(100% - var(--space-6)));
      padding: var(--space-5);
      color: var(--text);
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      box-shadow: var(--shadow);
    }

    dialog::backdrop {
      background: rgb(10 30 26 / 40%);
    }

    p {
      overflow-wrap: anywhere;
    }

    .actions {
      display: flex;
      flex-wrap: wrap;
      justify-content: flex-end;
      gap: var(--space-2);
      margin-top: var(--space-5);
    }
  `,
})
export class ConfirmDialog {
  protected readonly confirm = inject(Confirm);
  protected readonly i18n = inject(I18n);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');

  constructor() {
    effect(() => {
      const el = this.dialog().nativeElement;
      if (this.confirm.question()) {
        // After the buttons are rendered, so the dialog can focus the first one.
        queueMicrotask(() => {
          if (!el.open && this.confirm.question()) el.showModal();
        });
      } else if (el.open) {
        el.close();
      }
    });
    // A question belongs to the screen that asked it.
    inject(Router)
      .events.pipe(takeUntilDestroyed())
      .subscribe((event) => {
        if (event instanceof NavigationStart) this.confirm.answer(false);
      });
  }

  protected onCancel(event: Event): void {
    event.preventDefault();
    this.confirm.answer(false);
  }
}
