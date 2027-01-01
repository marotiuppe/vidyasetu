import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  input,
  linkedSignal,
  output,
  signal,
} from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { toSignal } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterLinkActive } from '@angular/router';
import { filter, map, startWith } from 'rxjs';

import { AuthService } from '../auth/auth.service';
import { I18n } from '../i18n/i18n';
import { Icon, IconName } from '../ui/icon';
import { NAV_GROUPS, NavGroupKey, NavItem } from './nav';

type ModuleKey = NavGroupKey | 'top';

const MODULE_ICONS: Record<ModuleKey, IconName> = {
  top: 'home',
  people: 'users',
  academics: 'book',
  finance: 'wallet',
  communication: 'megaphone',
  campus: 'cap',
  admin: 'building',
  account: 'gear',
  legal: 'lock',
};

const FAVOURITES_KEY = 'sms.menuFavourites';

function storedFavourites(): string[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(FAVOURITES_KEY) ?? '[]');
    return Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : [];
  } catch {
    return [];
  }
}

interface Screen {
  path: string;
  label: string;
  /** Shows the unread notices count. */
  unread: boolean;
  /** Shows the unread in-app alerts count. */
  alerts: boolean;
}

interface Folder {
  path: string;
  label: string;
  screens: Screen[];
}

interface Module {
  key: ModuleKey;
  label: string;
  screens: Screen[];
  folders: Folder[];
  all: Screen[];
}

/**
 * The two-level menu: a rail of module tiles and, beside it, the chosen module's screens and the
 * starred favourites. Which entries a role may see is decided by the shell.
 */
@Component({
  selector: 'sms-side-menu',
  imports: [Icon, NgTemplateOutlet, RouterLink, RouterLinkActive],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './side-menu.html',
  styleUrl: './side-menu.css',
  host: { '[class.collapsed]': 'collapsed()', '[class.solo]': 'solo()' },
})
export class SideMenu {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  protected readonly i18n = inject(I18n);

  readonly items = input.required<NavItem[]>();
  readonly collapsed = input(false);
  readonly schoolName = input.required<string>();
  readonly roleLabel = input('');
  readonly logoUrl = input<string | null>(null);
  readonly unread = input(0);
  readonly alertUnread = input(0);

  readonly toggled = output<void>();
  readonly picked = output<void>();
  readonly logoFailed = output<void>();

  private readonly url = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map(() => this.router.url.split('?')[0]),
      startWith(this.router.url.split('?')[0]),
    ),
    { requireSync: true },
  );

  protected readonly modules = computed<Module[]>(() =>
    (['top', ...NAV_GROUPS] as const)
      .map((key) => this.module(key))
      .filter((m) => m.all.length > 0),
  );

  private readonly allScreens = computed(() => this.modules().flatMap((m) => m.all));

  /** Follows the open screen, until another tile is chosen. */
  protected readonly selected = linkedSignal<ModuleKey>(() => {
    const url = this.url();
    const item = [...this.items()]
      .sort((a, b) => b.path.length - a.path.length)
      .find((i) => url === i.path || url.startsWith(`${i.path}/`));
    return item?.group ?? 'top';
  });

  protected readonly current = computed<Module>(() => {
    const key = this.selected();
    return this.modules().find((m) => m.key === key) ?? this.module(key);
  });

  private readonly starred = signal(storedFavourites());

  protected readonly favourites = computed(() => {
    const starred = this.starred();
    return this.allScreens().filter((s) => starred.includes(s.path));
  });

  /** Folders the user opened or closed by hand; otherwise the one with the open screen is open. */
  private readonly folded = signal<Record<string, boolean>>({});

  /** Nothing to choose between: a module list holding only the home screen. */
  protected readonly solo = computed(
    () =>
      this.current().key === 'top' &&
      this.current().all.length === 1 &&
      this.favourites().length === 0,
  );

  protected icon(key: ModuleKey): IconName {
    return MODULE_ICONS[key];
  }

  protected choose(module: ModuleKey): void {
    this.selected.set(module);
    const only = this.modules().find((m) => m.key === module)?.all;
    // A module with one screen opens it straight away.
    if (only?.length === 1) void this.router.navigateByUrl(only[0].path);
    else if (this.collapsed()) this.toggled.emit();
  }

  protected isOpen(folder: Folder): boolean {
    const byHand = this.folded()[folder.path];
    const url = this.url();
    return byHand ?? (url === folder.path || url.startsWith(`${folder.path}/`));
  }

  protected toggleFolder(folder: Folder): void {
    this.folded.update((all) => ({ ...all, [folder.path]: !this.isOpen(folder) }));
  }

  protected isStarred(path: string): boolean {
    return this.starred().includes(path);
  }

  protected toggleStar(path: string): void {
    this.starred.update((all) =>
      all.includes(path) ? all.filter((p) => p !== path) : [...all, path],
    );
    try {
      localStorage.setItem(FAVOURITES_KEY, JSON.stringify(this.starred()));
    } catch {
      // Storage is blocked: favourites last for this visit only.
    }
  }

  /** A screen with screens below it is only active on its own address. */
  protected exact(path: string): boolean {
    return path === '/' || this.allScreens().some((s) => s.path.startsWith(`${path}/`));
  }

  private module(key: NavGroupKey | 'top'): Module {
    const screens: Screen[] = [];
    const folders: Folder[] = [];
    for (const item of this.items().filter((i) => (i.group ?? 'top') === key && !i.soon)) {
      const label = item.labelKey ? this.i18n.t(item.labelKey) : item.label;
      const unread = item.unreadBadge === true;
      const alerts = item.alertBadge === true;
      const children = (item.children ?? []).filter(
        (c) => !c.roles || this.auth.hasRole(...c.roles),
      );
      if (children.length > 1) {
        folders.push({
          path: item.path,
          label,
          screens: children.map((c) => ({
            path: c.path,
            label: this.i18n.t(c.labelKey),
            unread: false,
            alerts: false,
          })),
        });
      } else {
        screens.push({ path: item.path, label, unread, alerts });
      }
    }
    return {
      key,
      label: this.i18n.t(key === 'top' ? 'app.nav.overview' : `app.nav.group.${key}`),
      screens,
      folders,
      all: [...screens, ...folders.flatMap((f) => f.screens)],
    };
  }
}
