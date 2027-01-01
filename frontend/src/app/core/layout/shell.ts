import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  effect,
  inject,
  signal,
  untracked,
  ElementRef,
  viewChild,
  afterNextRender,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { Location } from '@angular/common';
import { NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { filter, map, startWith } from 'rxjs';

import { NoticesService } from '../api/notices.service';
import { AlertsService } from '../api/alerts.service';
import { NoticeBell } from './notice-bell';
import { SchoolService } from '../api/school.service';
import { SettingsService } from '../api/settings.service';
import { AuthService } from '../auth/auth.service';
import { I18n } from '../i18n/i18n';
import { localeOf } from '../ui/dates';
import { SiteNotice } from './site-notice';
import { Icon } from '../ui/icon';
import { GlobalSearch, ScreenLink } from './global-search';
import { NAV_ITEMS, ROLE_LABEL_KEYS } from './nav';
import { SideMenu } from './side-menu';
import { GO_KEYS, isBusy, setSingleKeys, singleKeysOn } from './shortcuts';
import { Drawer } from '../ui/drawer';

const PRODUCT_NAME = 'Vidyasetu';
const NOTICE_POLL_MS = 120_000;
const COLLAPSED_KEY = 'sms.sidebarCollapsed';

/** The choice is a per-browser convenience; storage can be blocked, then it lasts for the visit. */
function storedCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSED_KEY) === '1';
  } catch {
    return false;
  }
}

@Component({
  selector: 'sms-shell',
  imports: [RouterOutlet, RouterLink, Icon, SideMenu, SiteNotice, GlobalSearch, Drawer, NoticeBell],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './shell.html',
  styleUrl: './shell.css',
  host: {
    '(document:click)': 'userMenuOpen.set(false)',
    '(document:keydown.escape)': 'closeOverlays()',
    '(document:keydown)': 'onShortcut($event)',
  },
})
export class Shell {
  protected readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly location = inject(Location);
  protected readonly school = inject(SchoolService);
  private readonly notices = inject(NoticesService);
  private readonly alerts = inject(AlertsService);
  private readonly settings = inject(SettingsService);
  protected readonly i18n = inject(I18n);

  protected readonly menuOpen = signal(false);
  private readonly menuButton = viewChild<ElementRef<HTMLButtonElement>>('menuButton');
  protected readonly userMenuOpen = signal(false);
  protected readonly year = this.school.year;
  protected readonly unread = this.notices.unread;
  protected readonly alertUnread = this.alerts.unread;
  protected readonly noticesEnabled = computed(
    () => this.auth.user()?.school_id != null && !this.auth.hasRole('super_admin'),
  );

  protected readonly logoUrl = this.school.logoUrl;
  protected readonly logoFailed = signal(false);
  protected readonly showSchoolLogo = computed(() => this.logoUrl() !== null && !this.logoFailed());

  protected readonly schoolName = computed(() => this.school.name() ?? PRODUCT_NAME);
  protected readonly roleLabel = computed(() => {
    const user = this.auth.user();
    return user ? this.i18n.t(ROLE_LABEL_KEYS[user.role]) : '';
  });
  protected readonly initials = computed(() => {
    const name = this.auth.user()?.full_name ?? '';
    return (
      name
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 2)
        .map((part) => part[0]?.toUpperCase())
        .join('') || '?'
    );
  });
  protected readonly navItems = computed(() => {
    const role = this.auth.user()?.role;
    return NAV_ITEMS.filter(
      (item) =>
        (!item.roles || (role !== undefined && item.roles.includes(role))) &&
        this.settings.isModuleOn(item.feature),
    );
  });

  /** Every menu screen this user can open, for the top bar search. */
  protected readonly screenLinks = computed<ScreenLink[]>(() =>
    this.navItems()
      .filter((item) => !item.soon)
      .flatMap((item) => {
        const label = item.labelKey ? this.i18n.t(item.labelKey) : item.label;
        const module = this.i18n.t(item.group ? `app.nav.group.${item.group}` : 'app.nav.overview');
        const children = (item.children ?? []).filter(
          (c) => !c.roles || this.auth.hasRole(...c.roles),
        );
        if (children.length > 1) {
          return children.map((c) => ({
            url: c.path,
            title: this.i18n.t(c.labelKey),
            subtitle: `${module} · ${label}`,
          }));
        }
        return [{ url: item.path, title: label, subtitle: module }];
      }),
  );

  /** Wide screens only: the sidebar shows icons alone. */
  protected readonly collapsed = signal(storedCollapsed());

  protected toggleCollapsed(): void {
    this.collapsed.update((on) => !on);
    try {
      localStorage.setItem(COLLAPSED_KEY, this.collapsed() ? '1' : '0');
    } catch {
      // Storage is blocked: keep the choice for this visit only.
    }
  }

  /** The active route's breadcrumb: a translation key (`titleKey`) or the English `title`. */
  private readonly crumb = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map(() => this.currentCrumb()),
      startWith(this.currentCrumb()),
    ),
    { initialValue: { key: 'app.nav.overview', title: 'Overview' } as Crumb },
  );

  /** Re-translated when the language changes. */
  protected readonly title = computed(() => {
    const crumb = this.crumb();
    return crumb.key !== undefined ? this.i18n.t(crumb.key) : (crumb.title ?? '');
  });

  private readonly path = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map(() => this.routeTrail()),
      startWith(this.routeTrail()),
    ),
    { initialValue: [] as TrailStep[] },
  );

  /** School portal, then every titled route down to this screen; all but the last are links. */
  protected readonly trail = computed(() => {
    const steps = this.path().map((s) => ({
      link: s.link,
      label: s.key !== undefined ? this.i18n.t(s.key) : s.title,
    }));
    // A flat route such as /fees/concessions still sits under its menu entry.
    const first = steps[0];
    const parent = first && this.navItems().find((i) => first.link.startsWith(`${i.path}/`));
    if (parent && parent.path !== '/') {
      const label = parent.labelKey ? this.i18n.t(parent.labelKey) : parent.label;
      steps.unshift({ link: parent.path, label });
    }
    return [{ link: '/', label: this.i18n.t('app.shell.portal') }, ...steps];
  });

  /** The dashboard's greeting is its page heading. */
  protected readonly isHome = computed(() => this.crumb().key === 'app.nav.overview');
  protected readonly firstName = computed(() => this.auth.user()?.full_name.split(' ')[0] ?? '');
  protected readonly today = computed(() => {
    this.crumb(); // a new day shows on the next visit
    return new Date().toLocaleDateString(localeOf(this.i18n.lang()), {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    });
  });

  private readonly search = viewChild(GlobalSearch);
  protected readonly helpOpen = signal(false);
  protected readonly singleKeys = signal(singleKeysOn());
  private goPressedAt = 0;

  /** The "go to" shortcuts this user has, with the menu's own labels. */
  protected readonly goKeys = computed(() =>
    GO_KEYS.flatMap(({ key, path }) => {
      const item = this.navItems().find((i) => i.path === path && !i.soon);
      return item
        ? [{ key, path, label: item.labelKey ? this.i18n.t(item.labelKey) : item.label }]
        : [];
    }),
  );

  /** The history position of the first signed-in screen; "back" stops there, not at sign-in. */
  private firstScreen = 0;

  private historyPosition(): number {
    const state = this.location.getState() as { navigationId?: number } | null;
    return state?.navigationId ?? 1;
  }

  protected toggleSingleKeys(on: boolean): void {
    this.singleKeys.set(on);
    setSingleKeys(on);
  }

  protected onShortcut(event: KeyboardEvent): void {
    if (event.defaultPrevented || event.repeat || event.altKey || isBusy(event.target)) return;
    if (event.ctrlKey || event.metaKey) {
      // Back to the screen before, and (with Shift) forward again. Fields are left alone above,
      // where Ctrl+Backspace deletes a word.
      if (event.key === 'Backspace') {
        event.preventDefault();
        if (event.shiftKey) this.location.forward();
        else if (this.historyPosition() > this.firstScreen) this.location.back();
        return;
      }
      if (event.key.toLowerCase() !== 'k') return;
      event.preventDefault();
      this.search()?.focus();
      return;
    }
    if (event.key === '?') {
      event.preventDefault();
      this.helpOpen.set(true);
      return;
    }
    if (!this.singleKeys()) return;
    const key = event.key.toLowerCase();
    if (Date.now() - this.goPressedAt < 1500) {
      this.goPressedAt = 0;
      const target = this.goKeys().find((g) => g.key === key);
      if (target) {
        event.preventDefault();
        void this.router.navigateByUrl(target.path);
      }
      return;
    }
    if (key === '/') {
      event.preventDefault();
      this.search()?.focus();
    } else if (key === 'b') {
      this.toggleCollapsed();
    } else if (key === 'g') {
      this.goPressedAt = Date.now();
    } else if (key === 'n') {
      // The screen's main "new" button, where it has one.
      const add = document.querySelector<HTMLElement>('#main-content .page-header .btn-primary');
      if (add) {
        event.preventDefault();
        add.click();
      }
    }
  }

  /** The open screen's own title and subtitle, shown in the top bar on wide screens. */
  protected readonly heading = signal<{ title: string; subtitle: string } | null>(null);

  /** Copies the page header of the screen (not of a side panel) whenever the page changes. */
  private watchHeading(destroyRef: DestroyRef): void {
    const main = document.getElementById('main-content');
    if (!main) return;
    const read = () => {
      const header = [...main.querySelectorAll('.page-header')].find(
        (el) => !el.closest('sms-drawer'),
      );
      const text = (selector: string) => header?.querySelector(selector)?.textContent?.trim() ?? '';
      const title = text('.page-title');
      const subtitle = text('.page-subtitle');
      const now = this.heading();
      if (now?.title !== title || now.subtitle !== subtitle) {
        this.heading.set(title ? { title, subtitle } : null);
      }
    };
    const observer = new MutationObserver(read);
    observer.observe(main, { childList: true, subtree: true, characterData: true });
    read();
    destroyRef.onDestroy(() => observer.disconnect());
  }

  constructor() {
    const destroyRef = inject(DestroyRef);
    afterNextRender(() => {
      this.firstScreen = this.historyPosition();
      this.watchHeading(destroyRef);
    });
    effect(() => {
      this.logoUrl();
      this.logoFailed.set(false);
    });
    // While a forced step (password change, two-factor setup, policy acceptance) is pending the
    // API refuses these calls, so they run once, as soon as nothing is pending any more. A refused
    // call would also pull the user off the recovery-codes screen before the codes are saved.
    let started = false;
    effect(() => {
      const user = this.auth.user();
      if (started || !user || user.mfa_setup_required || user.must_change_password) return;
      if (this.auth.policyGate() !== false) return;
      started = true;
      untracked(() => {
        this.school.load();
        this.settings.load();
        this.notices.refresh();
        this.alerts.refresh();
      });
    });
    const timer = setInterval(() => {
      if (started) {
        this.notices.refresh();
        this.alerts.refresh();
      }
    }, NOTICE_POLL_MS);
    destroyRef.onDestroy(() => clearInterval(timer));
    this.router.events
      .pipe(filter((event) => event instanceof NavigationEnd))
      .subscribe(() => this.closeOverlays());
  }

  protected skipToContent(event: Event): void {
    // A plain "#main-content" link would resolve against the base URL and leave the screen.
    event.preventDefault();
    document.getElementById('main-content')?.focus();
  }

  protected toggleMenu(): void {
    this.menuOpen.update((open) => !open);
    if (this.menuOpen()) {
      // Once the drawer is visible, move into it.
      setTimeout(() => document.querySelector<HTMLElement>('#sidebar .tile.active')?.focus(), 250);
    }
  }

  protected toggleUserMenu(event: Event): void {
    event.stopPropagation();
    this.userMenuOpen.update((open) => !open);
  }

  protected closeOverlays(): void {
    if (this.menuOpen()) this.menuButton()?.nativeElement.focus();
    this.menuOpen.set(false);
    this.userMenuOpen.set(false);
  }

  private routeTrail(): TrailStep[] {
    const steps: TrailStep[] = [];
    const segments: string[] = [];
    let route = this.router.routerState.snapshot.root;
    while (route.firstChild) {
      route = route.firstChild;
      segments.push(...route.url.map((u) => u.path));
      // The route's own data: inherited data would repeat the parent's title.
      const data = route.routeConfig?.data;
      const title: unknown = data?.['title'];
      const key: unknown = data?.['titleKey'];
      if (typeof title !== 'string' || steps.at(-1)?.title === title) continue;
      steps.push({
        link: `/${segments.join('/')}`,
        title,
        key: typeof key === 'string' ? key : undefined,
      });
    }
    return steps;
  }

  private currentCrumb(): Crumb {
    let route = this.router.routerState.snapshot.root;
    while (route.firstChild) {
      route = route.firstChild;
    }
    const key: unknown = route.data['titleKey'];
    const title: unknown = route.data['title'];
    if (typeof key === 'string') {
      return { key, title: typeof title === 'string' ? title : undefined };
    }
    return { title: typeof title === 'string' ? title : 'Overview' };
  }
}

interface TrailStep {
  link: string;
  title: string;
  key?: string;
}

interface Crumb {
  key?: string;
  title?: string;
}
