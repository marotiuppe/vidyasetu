import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  afterNextRender,
  effect,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { Title } from '@angular/platform-browser';
import { RouterLink } from '@angular/router';

import { SiteService } from '../../core/api/site.service';
import { I18n } from '../../core/i18n/i18n';
import { LegalLinks } from '../../core/legal/legal-links';
import { Icon } from '../../core/ui/icon';
import { LangSwitch } from '../../core/ui/lang-switch';
import { LandingContact } from './landing-contact';
import { LandingCta } from './landing-cta';
import { LandingFeatures } from './landing-features';
import { LandingFaq } from './landing-faq';
import { LandingHero } from './landing-hero';
import { LandingModules } from './landing-modules';
import { startLandingMotion } from './landing-motion';
import { LandingSteps } from './landing-steps';
import { LandingStory } from './landing-story';
import { LandingViewer } from './landing-viewer';
import { Viewer } from './viewer';
import { scrollToId } from './scroll';

const SECTIONS = [
  { id: 'about', key: 'public.lp.nav.about' },
  { id: 'features', key: 'public.nav.features' },
  { id: 'how', key: 'public.nav.how' },
  { id: 'faq', key: 'public.lp.nav.faq' },
  { id: 'contact', key: 'public.lp.nav.contact' },
];

/** Public landing page shown at "/" to visitors who are not signed in. */
@Component({
  selector: 'sms-landing',
  imports: [
    RouterLink,
    Icon,
    LandingHero,
    LandingStory,
    LandingFeatures,
    LandingSteps,
    LandingCta,
    LandingContact,
    LandingFaq,
    LandingModules,
    LandingViewer,
    LegalLinks,
    LangSwitch,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './landing.html',
  styleUrl: './landing.css',
  host: {
    class: 'lp-theme',
    '(window:scroll)': 'onScroll()',
    '(keydown.escape)': 'open.set(false)',
  },
})
export class Landing {
  protected readonly i18n = inject(I18n);
  private readonly site = inject(SiteService);
  protected readonly notices = this.site.notices;
  protected readonly sections = SECTIONS;
  protected readonly year = new Date().getFullYear();
  protected readonly open = signal(false);
  protected readonly scrolled = signal(false);
  private readonly main = viewChild.required<ElementRef<HTMLElement>>('main');

  constructor() {
    const viewer = inject(Viewer);
    const title = inject(Title);
    const previous = title.getTitle();
    const host = inject<ElementRef<HTMLElement>>(ElementRef);
    const destroyRef = inject(DestroyRef);
    let stop: (() => void) | undefined;
    this.site.load();
    effect(() => title.setTitle(this.i18n.t('public.landing.pageTitle')));
    afterNextRender(() => (stop = startLandingMotion(host.nativeElement)));
    destroyRef.onDestroy(() => {
      stop?.();
      viewer.close();
      title.setTitle(previous);
    });
  }

  protected onScroll(): void {
    this.scrolled.set(window.scrollY > 24);
  }

  protected goTo(event: Event, id: string): void {
    this.open.set(false);
    scrollToId(event, id);
  }

  protected skip(event: Event): void {
    event.preventDefault();
    this.main().nativeElement.focus();
  }
}
