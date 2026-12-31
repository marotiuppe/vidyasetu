import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  afterNextRender,
  inject,
  signal,
  viewChild,
} from '@angular/core';

import { Zoom } from './viewer';
import { I18n } from '../../core/i18n/i18n';

/** Name of the dictionary keys and of the picture for each feature card. */
const FEATURES = [
  { key: 'students', image: 'card-students' },
  { key: 'attendance', image: 'card-attendance' },
  { key: 'fees', image: 'card-fees' },
  { key: 'notices', image: 'card-notices' },
  { key: 'portal', image: 'card-portal' },
  { key: 'branches', image: 'card-branches' },
];
const SPEED = 30; // pixels per second

/** A row of feature cards that drifts by itself, can be dragged, and pauses when touched. */
@Component({
  selector: 'sms-landing-features',
  imports: [Zoom],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './landing-features.html',
  styleUrl: './landing-features.css',
})
export class LandingFeatures {
  protected readonly i18n = inject(I18n);
  /** The list twice, so the row can loop without a jump. */
  protected readonly cards = [...FEATURES, ...FEATURES].map((f, i) => ({
    ...f,
    id: i,
    copy: i >= FEATURES.length,
  }));
  protected readonly paused = signal(false);
  private readonly track = viewChild.required<ElementRef<HTMLElement>>('track');
  private hovering = false;
  private dragFrom: { x: number; left: number } | null = null;

  constructor() {
    const destroyRef = inject(DestroyRef);
    afterNextRender(() => {
      if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        this.paused.set(true);
      }
      const el = this.track().nativeElement;
      let position = el.scrollLeft;
      let last = performance.now();
      let frame = 0;
      const step = (now: number): void => {
        const passed = Math.min(now - last, 100) / 1000;
        last = now;
        if (this.paused() || this.hovering || this.dragFrom) {
          position = el.scrollLeft;
        } else {
          const half = el.scrollWidth / 2;
          position = (position + SPEED * passed) % half;
          el.scrollLeft = position;
        }
        frame = requestAnimationFrame(step);
      };
      frame = requestAnimationFrame(step);
      destroyRef.onDestroy(() => cancelAnimationFrame(frame));
    });
  }

  protected hold(on: boolean): void {
    this.hovering = on;
    if (!on) this.dragFrom = null;
  }

  protected down(event: PointerEvent): void {
    // Touch screens scroll natively; dragging is for the mouse.
    if (event.pointerType !== 'mouse') return;
    this.dragFrom = { x: event.clientX, left: this.track().nativeElement.scrollLeft };
  }

  protected move(event: PointerEvent): void {
    if (!this.dragFrom) return;
    this.track().nativeElement.scrollLeft = this.dragFrom.left - (event.clientX - this.dragFrom.x);
  }

  protected up(): void {
    this.dragFrom = null;
  }
}
