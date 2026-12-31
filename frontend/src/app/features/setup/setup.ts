import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { Observable } from 'rxjs';

import {
  AcademicYear,
  AcademicsApi,
  Branch,
  SchoolClass,
  Section,
} from '../../core/api/academics.api';
import { apiErrorMessage } from '../../core/api/api-error';
import { AuthService } from '../../core/auth/auth.service';
import { CreateKind, idParam, safeReturnUrl } from '../../core/create/create-new';
import { ReturnStateService } from '../../core/create/return-state.service';
import { I18n } from '../../core/i18n/i18n';
import { formatDate } from '../../core/ui/dates';
import { Drawer } from '../../core/ui/drawer';
import { Confirm } from '../../core/ui/confirm';

/** Record kinds this screen can create (branches are created on the Branches screen). */
const SETUP_KINDS: CreateKind[] = ['academic_year', 'class', 'section'];

@Component({
  selector: 'sms-setup',
  imports: [ReactiveFormsModule, Drawer],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './setup.html',
  styleUrl: './setup.css',
})
export class Setup {
  private readonly confirm = inject(Confirm);
  private readonly api = inject(AcademicsApi);
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly auth = inject(AuthService);
  private readonly route = inject(ActivatedRoute);
  private readonly returnState = inject(ReturnStateService);
  protected readonly i18n = inject(I18n);

  protected readonly formatDate = formatDate;
  protected readonly years = signal<AcademicYear[]>([]);
  protected readonly branches = signal<Branch[]>([]);
  protected readonly classes = signal<SchoolClass[]>([]);
  protected readonly sections = signal<Section[]>([]);
  protected readonly error = signal<string | null>(null);
  /** Which form is open in the side panel. */
  protected readonly adding = signal<CreateKind | null>(null);

  /** The record being edited, or null while the panel adds a new one. */
  protected readonly editingId = signal<number | null>(null);

  private readonly query = toSignal(this.route.queryParamMap, {
    requireSync: true,
  });
  /** Set when another screen sent the user here to create one record. */
  protected readonly createKind = computed<CreateKind | null>(() => {
    const kind = this.query().get('create');
    return SETUP_KINDS.find((k) => k === kind) ?? null;
  });
  protected readonly returnTo = computed(() => safeReturnUrl(this.query().get('returnTo')));
  protected readonly from = computed(
    () => this.query().get('from')?.trim() || this.i18n.t('admin.setup.defaultFrom'),
  );
  /** The banner and the automatic return only apply when both parameters are valid. */
  protected readonly returning = computed(
    () => this.createKind() !== null && this.returnTo() !== null,
  );
  protected readonly kindLabel = computed(() => {
    const kind = this.createKind();
    return kind ? this.i18n.t(`admin.setup.kind.${kind}`) : '';
  });

  protected readonly canManageYears = computed(() => this.auth.hasRole('school_owner'));
  // Users tied to one branch do not need to pick a branch.
  protected readonly needsBranch = computed(() => this.auth.user()?.branch_id == null);

  protected readonly yearForm = this.fb.group({
    name: ['', Validators.required],
    start_date: ['', Validators.required],
    end_date: ['', Validators.required],
    is_current: [false],
  });
  protected readonly classForm = this.fb.group({
    name: ['', Validators.required],
    level: [1, [Validators.required, Validators.min(1), Validators.max(12)]],
    branch_id: [0],
  });
  protected readonly sectionForm = this.fb.group({
    class_id: [0, Validators.min(1)],
    name: ['', Validators.required],
  });

  constructor() {
    // Pre-fill from the page that asked for the record (ids only, nothing personal).
    const params = this.route.snapshot.queryParamMap;
    const branchId = idParam(params.get('branchId'));
    if (branchId) this.classForm.controls.branch_id.setValue(branchId);
    const classId = idParam(params.get('classId'));
    if (classId) this.sectionForm.controls.class_id.setValue(classId);

    this.reload();
    // Another screen asked for one record: open its form straight away.
    const kind = this.createKind();
    if (kind && (kind !== 'academic_year' || this.canManageYears())) this.adding.set(kind);
  }

  protected openForm(kind: CreateKind): void {
    this.error.set(null);
    this.resetForms();
    this.adding.set(kind);
  }

  /** Closing the panel another screen asked for goes back there, the same as cancelling. */
  protected closeForm(): void {
    const asked = this.returning() && this.adding() === this.createKind();
    this.error.set(null);
    this.adding.set(null);
    this.resetForms();
    if (asked) this.cancelCreate();
  }

  protected editYear(y: AcademicYear): void {
    this.openForm('academic_year');
    this.editingId.set(y.id);
    this.yearForm.setValue({
      name: y.name,
      start_date: y.start_date,
      end_date: y.end_date,
      is_current: y.is_current,
    });
  }

  protected editClass(c: SchoolClass): void {
    this.openForm('class');
    this.editingId.set(c.id);
    this.classForm.setValue({ name: c.name, level: c.level, branch_id: c.branch_id });
  }

  protected editSection(s: Section): void {
    this.openForm('section');
    this.editingId.set(s.id);
    this.sectionForm.setValue({ class_id: s.class_id, name: s.name });
  }

  protected async remove(kind: CreateKind): Promise<void> {
    const id = this.editingId();
    if (
      id === null ||
      !(await this.confirm.ask(this.i18n.t('admin.setup.confirmDelete'), 'confirm.delete'))
    )
      return;
    const path =
      kind === 'academic_year' ? 'academic-years' : kind === 'class' ? 'classes' : 'sections';
    this.error.set(null);
    this.api.remove(path, id).subscribe({
      next: () => {
        this.closeForm();
        this.reload();
      },
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });
  }

  private resetForms(): void {
    if (this.editingId() === null) return;
    this.editingId.set(null);
    this.yearForm.reset();
    this.classForm.reset();
    this.sectionForm.reset();
  }

  protected branchName(id: number): string {
    return this.branches().find((b) => b.id === id)?.name ?? `#${id}`;
  }

  protected className(id: number): string {
    return this.classes().find((c) => c.id === id)?.name ?? `#${id}`;
  }

  protected sectionsOf(classId: number): Section[] {
    return this.sections().filter((s) => s.class_id === classId);
  }

  protected addYear(): void {
    if (this.yearForm.invalid) return;
    const id = this.editingId();
    if (id !== null) {
      const { name, start_date, end_date } = this.yearForm.getRawValue();
      this.run(this.api.updateYear(id, { name, start_date, end_date }));
      return;
    }
    this.run(this.api.createYear(this.yearForm.getRawValue()), 'academic_year', () =>
      this.yearForm.reset(),
    );
  }

  protected makeCurrent(id: number): void {
    this.run(this.api.makeYearCurrent(id));
  }

  protected addClass(): void {
    if (this.classForm.invalid) return;
    const { name, level, branch_id } = this.classForm.getRawValue();
    const id = this.editingId();
    if (id !== null) {
      this.run(this.api.updateClass(id, { name, level }));
      return;
    }
    this.run(
      this.api.createClass({ name, level, branch_id: this.needsBranch() ? branch_id : null }),
      'class',
    );
  }

  protected addSection(): void {
    if (this.sectionForm.invalid) return;
    const id = this.editingId();
    if (id !== null) {
      this.run(this.api.updateSection(id, { name: this.sectionForm.getRawValue().name }));
      return;
    }
    this.run(this.api.createSection(this.sectionForm.getRawValue()), 'section', () =>
      this.sectionForm.controls.name.reset(),
    );
  }

  /** Leave without saving: the other page comes back with nothing selected for this record. */
  protected cancelCreate(): void {
    const back = this.returnTo();
    const kind = this.createKind();
    if (back && kind) this.returnState.cancel(back, kind);
  }

  private run<T extends { id: number }>(
    request: Observable<T>,
    kind?: CreateKind,
    onDone?: () => void,
  ): void {
    this.error.set(null);
    request.subscribe({
      next: (created) => {
        onDone?.();
        this.adding.set(null);
        this.resetForms();
        const back = this.returnTo();
        if (kind && back && this.createKind() === kind) {
          this.returnState.finish(back, kind, created.id);
          return;
        }
        this.reload();
      },
      error: (err: unknown) => this.error.set(apiErrorMessage(err)),
    });
  }

  private reload(): void {
    this.api.branches().subscribe((b) => this.branches.set(b));
    this.api.years().subscribe((y) => this.years.set(y));
    this.api.classes().subscribe((c) => this.classes.set(c));
    this.api.sections().subscribe((s) => this.sections.set(s));
  }
}
