import { HttpErrorResponse } from '@angular/common/http';

import { ReceiptStatus } from '../../core/api/fee-receipts.api';

/** Largest screenshot the school accepts (2 MB). The server checks the same limit. */
export const RECEIPT_MAX_BYTES = 2 * 1024 * 1024;
export const RECEIPT_MIME_TYPES: readonly string[] = ['image/png', 'image/jpeg'];
export const RECEIPT_FILE_ACCEPT = 'image/png,image/jpeg';

const UTR_PATTERN = /^[A-Z0-9]{8,35}$/;

/** Trimmed and upper-cased, as the server stores a UTR. */
export function normalizeUtr(text: string): string {
  return text.trim().toUpperCase();
}

/** A UTR is 8 to 35 letters or digits once normalised. */
export function isValidUtr(text: string): boolean {
  return UTR_PATTERN.test(normalizeUtr(text));
}

/**
 * The problem with a chosen screenshot, as a key suffix (`file` or `fileSize`), or null when it is
 * fine. Only the type and size are checked here; the server also checks the file contents.
 */
export function fileProblem(file: File | null): 'file' | 'fileSize' | null {
  if (!file) return 'file';
  if (!RECEIPT_MIME_TYPES.includes(file.type)) return 'file';
  if (file.size > RECEIPT_MAX_BYTES) return 'fileSize';
  return null;
}

const CODE_KEYS: Record<string, string> = {
  duplicate_utr: 'receipts.error.duplicateUtr',
  duplicate_receipt: 'receipts.error.duplicateReceipt',
  receipt_upload_disabled: 'receipts.error.disabled',
};

/** Translation key for a receipt-specific backend error code, or null for the general message. */
export function receiptErrorKey(err: unknown): string | null {
  if (!(err instanceof HttpErrorResponse)) return null;
  const code: unknown = err.error?.code;
  return typeof code === 'string' ? (CODE_KEYS[code] ?? null) : null;
}

/** Badge class for a receipt status; the text label always carries the meaning. */
export function receiptStatusClass(status: ReceiptStatus): string {
  switch (status) {
    case 'approved':
      return 'badge-success';
    case 'rejected':
      return 'badge-danger';
    default:
      return 'badge-warn';
  }
}
