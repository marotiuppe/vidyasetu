/** Keyboard shortcuts of the app shell: which key does what, and when keys must be left alone. */

/** "g" then one of these keys opens the screen, when the role has it in the menu. */
export const GO_KEYS: { key: string; path: string }[] = [
  { key: 'd', path: '/' },
  { key: 's', path: '/students' },
  { key: 'a', path: '/attendance' },
  { key: 'f', path: '/fees' },
  { key: 'n', path: '/notices' },
  { key: 'e', path: '/exams' },
  { key: 't', path: '/timetable' },
  { key: 'h', path: '/homework' },
  { key: 'l', path: '/library' },
  { key: 'm', path: '/admissions' },
  { key: 'p', path: '/staff' },
  { key: 'u', path: '/users' },
  { key: 'c', path: '/certificates' },
  { key: 'r', path: '/results' },
  { key: 'o', path: '/settings' },
];

const STORAGE_KEY = 'sms-shortcuts';

/** Single-key shortcuts can be switched off (they can clash with voice input). */
export function singleKeysOn(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) !== 'off';
  } catch {
    return true;
  }
}

export function setSingleKeys(on: boolean): void {
  try {
    localStorage.setItem(STORAGE_KEY, on ? 'on' : 'off');
  } catch {
    // Storage blocked: the choice lasts until reload.
  }
}

/** True while the user is typing, or a panel or dialog is open. */
export function isBusy(target: EventTarget | null): boolean {
  const el = target instanceof HTMLElement ? target : null;
  return (
    !!el?.closest('input, textarea, select, [contenteditable="true"]') ||
    document.querySelector('dialog[open]') !== null
  );
}
