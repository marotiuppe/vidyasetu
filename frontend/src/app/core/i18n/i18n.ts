import { DOCUMENT } from '@angular/common';
import { Injectable, inject, signal } from '@angular/core';

import { setErrorTranslator } from '../api/api-error';
import { EN } from './en';

export type Lang = 'en' | 'mr';

const LANG_KEY = 'sms-lang';
const PICKED_KEY = 'sms-lang-picked';

/** English ships with the app; Marathi is fetched the first time it is chosen. */
const DICTIONARIES: Record<Lang, Record<string, string> | null> = { en: EN, mr: null };

/** Active UI language and string lookup. English is the fallback for any missing key. */
@Injectable({ providedIn: 'root' })
export class I18n {
  private readonly doc = inject(DOCUMENT);
  private readonly current = signal<Lang>('en');
  readonly lang = this.current.asReadonly();

  private wanted: Lang = 'en';
  /** Set once the user picks a language on this device; a default must not replace that pick. */
  private picked = false;
  /** Settles when the language remembered on this device is ready to show. */
  readonly ready: Promise<void>;

  constructor() {
    setErrorTranslator((key) => this.t(key));
    let stored: string | null = null;
    try {
      stored = localStorage.getItem(LANG_KEY);
      this.picked = localStorage.getItem(PICKED_KEY) === '1';
    } catch {
      // Storage blocked: stay in English.
    }
    this.ready = this.use(stored);
  }

  /** The user's own pick from a language switch, remembered above any school or app default. */
  choose(code: Lang): void {
    this.picked = true;
    try {
      localStorage.setItem(PICKED_KEY, '1');
    } catch {
      // Storage blocked: the pick lasts until reload.
    }
    void this.use(code);
  }

  /** Apply the account's language: a saved personal one always, a default only without a pick. */
  useAccountLanguage(code: unknown, personal: boolean): void {
    if (personal || !this.picked) void this.use(code);
  }

  /** Switch language; unknown codes are ignored. */
  async use(code: unknown): Promise<void> {
    if (code !== 'en' && code !== 'mr') return;
    this.wanted = code;
    try {
      localStorage.setItem(LANG_KEY, code);
    } catch {
      // Storage blocked: the choice lasts until reload.
    }
    if (DICTIONARIES[code] === null) {
      try {
        DICTIONARIES[code] = (await import('./mr')).MR;
      } catch {
        return; // Offline before it was ever fetched: keep the current language.
      }
    }
    // Another choice may have been made while this one was loading.
    if (this.wanted !== code) return;
    this.current.set(code);
    this.doc.documentElement.lang = code;
  }

  /** Look up `key`; `{name}` placeholders are filled from `params`. Reads the language signal. */
  readonly t = (key: string, params?: Record<string, string | number>): string => {
    const text = DICTIONARIES[this.current()]?.[key] ?? EN[key] ?? key;
    return params ? text.replace(/\{(\w+)\}/g, (_m, p: string) => String(params[p] ?? '')) : text;
  };

  /** A server-defined string (label, group): translated from `prefix.<id>` when present, else the server text. */
  readonly server = (prefix: string, id: string, fallback: string): string =>
    DICTIONARIES[this.current()]?.[`${prefix}.${id}`] ?? fallback;
}
