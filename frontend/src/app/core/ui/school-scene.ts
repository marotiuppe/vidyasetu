import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  afterNextRender,
  inject,
  signal,
  viewChild,
} from '@angular/core';

import { I18n } from '../i18n/i18n';

/**
 * The village school picture behind the landing and sign-in pages. On wide screens a short
 * silent video plays over it; phones and people who turned motion off see the still picture.
 */
@Component({
  selector: 'sms-school-scene',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <img src="landing/school.jpg" alt="" width="1920" height="1080" />
    @if (moving()) {
      <video
        #video
        src="landing/school.mp4"
        poster="landing/school.jpg"
        autoplay
        loop
        playsinline
        aria-hidden="true"
        [muted]="true"
      ></video>
      <button type="button" [attr.aria-pressed]="paused()" (click)="toggle()">
        {{ i18n.t(paused() ? 'public.lp.features.play' : 'public.lp.features.pause') }}
      </button>
    }
  `,
  styles: `
    :host {
      display: block;
      position: relative;
      overflow: hidden;
      /* Sky colour of the picture, shown while it loads. */
      background: var(--art-sky-low);
    }

    img,
    video {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: var(--scene-position, right bottom);
    }

    button {
      position: absolute;
      right: var(--space-3);
      bottom: var(--space-3);
      z-index: 2;
      min-width: 72px;
      min-height: 44px;
      font-weight: 700;
      color: var(--art-ink);
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 999px;
      cursor: pointer;
    }
  `,
})
export class SchoolScene {
  protected readonly i18n = inject(I18n);
  protected readonly moving = signal(false);
  protected readonly paused = signal(false);
  private readonly video = viewChild<ElementRef<HTMLVideoElement>>('video');

  constructor() {
    afterNextRender(() => {
      this.moving.set(
        window.matchMedia('(min-width: 900px) and (prefers-reduced-motion: no-preference)').matches,
      );
    });
  }

  protected toggle(): void {
    const video = this.video()?.nativeElement;
    if (!video) return;
    if (video.paused) void video.play();
    else video.pause();
    this.paused.update((p) => !p);
  }
}
