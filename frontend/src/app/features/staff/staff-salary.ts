import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import {
  FormArray,
  FormControl,
  FormGroup,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';

import { apiErrorMessage } from '../../core/api/api-error';
import { SALARY_KINDS, SalaryKind, SalaryLine, StaffApi } from '../../core/api/staff.api';
import { I18n } from '../../core/i18n/i18n';
import { formatPaise, paiseToInput, parseRupeesToPaise } from '../../core/ui/money';
import { Icon } from '../../core/ui/icon';
import { fieldError, kindKey } from './staff-labels';

type LineGroup = FormGroup<{
  name: FormControl<string>;
  kind: FormControl<SalaryKind>;
  amount: FormControl<string>;
}>;

/**
 * Monthly salary lines of one staff member (earnings and deductions, in rupees). Saving replaces
 * every line. Read-only when `canEdit` is false (the viewer's own salary).
 */
@Component({
  selector: 'sms-staff-salary',
  imports: [Icon, ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './staff-salary.html',
  styleUrl: './staff-table.css',
})
export class StaffSalary {
  private readonly api = inject(StaffApi);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly i18n = inject(I18n);

  readonly userId = input.required<number>();
  readonly canEdit = input(false);

  protected readonly kinds = SALARY_KINDS;
  protected readonly kindKey = kindKey;
  protected readonly fieldError = (c: Parameters<typeof fieldError>[0]) =>
    fieldError(c, this.i18n.t);
  protected readonly formatPaise = formatPaise;

  protected readonly loading = signal(true);
  protected readonly saving = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly notice = signal<string | null>(null);
  /** Lines as the server last returned them, shown when the viewer cannot edit. */
  protected readonly saved = signal<SalaryLine[]>([]);

  protected readonly form = this.fb.group({
    lines: this.fb.array<LineGroup>([]),
  });
  private readonly formValue = toSignal(this.form.valueChanges, {
    initialValue: this.form.getRawValue(),
  });

  /** Live totals while editing; amounts that do not parse are left out. */
  protected readonly liveTotals = computed(() => {
    this.formValue();
    let gross = 0;
    let deductions = 0;
    for (const line of this.lines.controls) {
      const v = line.getRawValue();
      const paise = parseRupeesToPaise(v.amount) ?? 0;
      if (v.kind === 'deduction') deductions += paise;
      else gross += paise;
    }
    return { gross, deductions };
  });

  protected get lines(): FormArray<LineGroup> {
    return this.form.controls.lines;
  }

  constructor() {
    effect(() => {
      const id = this.userId();
      untracked(() => this.load(id));
    });
  }

  protected add(): void {
    this.lines.push(this.lineGroup());
    this.notice.set(null);
  }

  protected remove(index: number): void {
    this.lines.removeAt(index);
  }

  protected save(): void {
    if (this.saving()) return;
    this.error.set(null);
    this.notice.set(null);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const lines: SalaryLine[] = [];
    for (const line of this.lines.controls) {
      const v = line.getRawValue();
      const paise = parseRupeesToPaise(v.amount);
      if (paise === null || paise <= 0) {
        this.error.set(this.i18n.t('staff.salary.amountInvalid'));
        line.controls.amount.setErrors({ invalid: true });
        line.controls.amount.markAsTouched();
        return;
      }
      lines.push({ name: v.name.trim(), kind: v.kind, amount_paise: paise });
    }
    this.saving.set(true);
    this.api.saveSalary(this.userId(), lines).subscribe({
      next: (res) => {
        this.saving.set(false);
        this.saved.set(res.lines);
        this.rebuild(res.lines);
        this.notice.set(this.i18n.t('staff.salary.saved'));
      },
      error: (err: unknown) => {
        this.saving.set(false);
        this.error.set(apiErrorMessage(err));
      },
    });
  }

  private load(id: number): void {
    this.loading.set(true);
    this.error.set(null);
    this.api.salary(id).subscribe({
      next: (res) => {
        this.saved.set(res.lines);
        this.rebuild(res.lines);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.error.set(apiErrorMessage(err));
        this.loading.set(false);
      },
    });
  }

  private rebuild(lines: SalaryLine[]): void {
    this.lines.clear();
    for (const line of lines) this.lines.push(this.lineGroup(line));
    this.form.markAsPristine();
  }

  private lineGroup(line?: SalaryLine): LineGroup {
    return this.fb.group({
      name: [line?.name ?? '', [Validators.required, Validators.maxLength(80)]],
      kind: [line?.kind ?? ('earning' as SalaryKind), Validators.required],
      amount: [line ? paiseToInput(line.amount_paise) : '', Validators.required],
    }) as LineGroup;
  }
}
