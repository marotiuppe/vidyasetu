import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

import { Role } from '../../core/auth/auth.models';
import { AuthService } from '../../core/auth/auth.service';
import {
  LIBRARY_CATALOGUE_ROLES,
  LIBRARY_MANAGE_ROLES,
  LIBRARY_MY_LOAN_ROLES,
} from '../../core/auth/permissions';
import { I18n } from '../../core/i18n/i18n';

interface LibraryTab {
  path: string;
  label: string;
  roles: Role[];
}

const TABS: LibraryTab[] = [
  { path: '/library/books', label: 'library.tab.books', roles: LIBRARY_CATALOGUE_ROLES },
  { path: '/library/loans', label: 'library.tab.loans', roles: LIBRARY_MANAGE_ROLES },
  { path: '/library/mine', label: 'library.tab.mine', roles: LIBRARY_MY_LOAN_ROLES },
];

/** Library module shell: the tabs a role may open, and the active tab's screen. */
@Component({
  selector: 'sms-library-page',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './library.html',
  styleUrl: './library.css',
})
export class LibraryPage {
  private readonly auth = inject(AuthService);
  protected readonly i18n = inject(I18n);

  protected readonly tabs = computed(() => TABS.filter((t) => this.auth.hasRole(...t.roles)));
}
