import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  OnDestroy,
  afterRenderEffect,
  inject,
  input,
  output,
  viewChild,
} from '@angular/core';

import { I18n } from '../i18n/i18n';
import { Icon } from './icon';

/**
 * Panel that slides in from the right, for details and edit forms. Wrap it in `@if`, or keep it
 * in the page and drive `open` when the content must exist while closed (a router outlet).
 * A native modal dialog, so focus is trapped and returns to the trigger on close.
 */
@Component({
  selector: 'sms-drawer',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './drawer.css',
  template: `
    <!-- The keyboard equivalent of the backdrop click is Esc, handled by (cancel). -->
    <!-- eslint-disable-next-line @angular-eslint/template/click-events-have-key-events, @angular-eslint/template/interactive-supports-focus -->
    <dialog
      #dialog
      [attr.aria-label]="label()"
      (cancel)="onCancel($event)"
      (pointerdown)="onPointerDown($event)"
      (click)="onClick($event)"
      (input)="typed = true"
    >
      <div class="panel-bar">
        <button
          type="button"
          class="close"
          [attr.aria-label]="i18n.t('app.drawer.close')"
          (click)="closed.emit()"
        >
          <sms-icon name="close" [size]="18" />
        </button>
      </div>
      <div class="panel-body">
        <ng-content />
      </div>
    </dialog>
  `,
})
export class Drawer implements OnDestroy {
  readonly open = input(true);
  readonly label = input<string | null>(null);
  readonly closed = output<void>();

  protected readonly i18n = inject(I18n);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');

  /** A stray click outside must not throw away what was typed. */
  protected typed = false;
  protected pressedBackdrop = false;
  private opener: HTMLElement | null = null;

  constructor() {
    afterRenderEffect(() => {
      const el = this.dialog().nativeElement;
      if (this.open() && !el.open) {
        this.typed = false;
        this.opener = document.activeElement as HTMLElement | null;
        el.showModal();
        el.scrollTop = 0;
      } else if (!this.open() && el.open) {
        el.close();
        this.restoreFocus();
      }
    });
  }

  ngOnDestroy(): void {
    this.dialog().nativeElement.close();
    this.restoreFocus();
  }

  /** After the panel has left the page, so the browser does not drop focus on the body. */
  private restoreFocus(): void {
    const opener = this.opener;
    this.opener = null;
    setTimeout(() => {
      const active = document.activeElement;
      if (opener?.isConnected && (!active || active === document.body)) opener.focus();
    });
  }

  protected onCancel(event: Event): void {
    event.preventDefault();
    this.closed.emit();
  }

  // A method on purpose: a template expression that evaluates to false makes Angular call
  // preventDefault(), which stops every field in the panel from taking focus.
  protected onPointerDown(event: Event): void {
    this.pressedBackdrop = event.target === this.dialog().nativeElement;
  }

  protected onClick(event: Event): void {
    const el = this.dialog().nativeElement;
    if (event.target === el && this.pressedBackdrop && !this.typed) this.closed.emit();
  }
}
