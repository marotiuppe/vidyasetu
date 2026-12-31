import { Directive, Injectable, computed, inject, input, signal } from '@angular/core';

export interface ViewerItem {
  kind: 'image' | 'video';
  src: string;
  label: string;
  captions?: { lang: string; src: string };
}

/** What the full screen dialog of the landing page is showing, if anything. */
@Injectable({ providedIn: 'root' })
export class Viewer {
  private readonly list = signal<ViewerItem[]>([]);
  private readonly index = signal(0);
  readonly item = computed<ViewerItem | null>(() => this.list()[this.index()] ?? null);
  /** "2 / 6" when there is more than one picture to move between. */
  readonly position = computed(() =>
    this.list().length > 1 ? `${this.index() + 1} / ${this.list().length}` : '',
  );

  show(item: ViewerItem, set: ViewerItem[] = [item]): void {
    this.list.set(set);
    this.index.set(
      Math.max(
        0,
        set.findIndex((x) => x.src === item.src),
      ),
    );
  }

  playTour(lang: string, label: string): void {
    const src = `landing/tour-${lang}`;
    this.show({ kind: 'video', src: `${src}.mp4`, label, captions: { lang, src: `${src}.vtt` } });
  }

  /** Moves to the next or previous picture, going round at the ends. */
  step(by: 1 | -1): void {
    const count = this.list().length;
    if (count > 1) this.index.update((i) => (i + by + count) % count);
  }

  close(): void {
    this.list.set([]);
  }
}

/** Makes a picture open full size on click or Enter. Its alt text is the caption. */
@Directive({
  selector: 'img[smsZoom]',
  host: {
    role: 'button',
    '[attr.tabindex]': 'zoomCopy() ? -1 : 0',
    '(pointerdown)': 'press($event)',
    '(click)': 'open($event)',
    '(keydown.enter)': 'show($event)',
    '(keydown.space)': 'show($event)',
  },
})
export class Zoom {
  /** A repeated copy in a looping row: clickable, but skipped by the keyboard. */
  readonly zoomCopy = input(false);
  private readonly viewer = inject(Viewer);
  private from = { x: 0, y: 0 };

  protected press(event: PointerEvent): void {
    this.from = { x: event.clientX, y: event.clientY };
  }

  protected open(event: MouseEvent): void {
    // The end of a drag on the feature row is not a click.
    if (Math.hypot(event.clientX - this.from.x, event.clientY - this.from.y) > 6) return;
    this.show(event);
  }

  protected show(event: Event): void {
    event.preventDefault();
    const img = event.target as HTMLImageElement;
    // The arrows move through the pictures of the same section, each only once.
    const group = img.closest('[data-gallery]');
    const set = new Map<string, ViewerItem>();
    for (const el of group?.querySelectorAll<HTMLImageElement>('img[smszoom]') ?? [img]) {
      const src = el.getAttribute('src') ?? '';
      set.set(src, { kind: 'image', src, label: el.alt });
    }
    const src = img.getAttribute('src') ?? '';
    this.viewer.show({ kind: 'image', src, label: img.alt }, [...set.values()]);
  }
}
