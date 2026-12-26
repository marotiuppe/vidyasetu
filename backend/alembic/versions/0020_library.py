"""library: titles, copies with accession numbers, and loans with fines

Titles belong to one branch; copies and loans carry school_id and branch_id too, with composite
keys so a copy can only belong to its title's branch and a loan to its copy's branch. A loan
lends a copy to exactly one borrower (a student, or a staff member of the branch). A copy has at
most one open loan (no returned_on), enforced by a partial unique index. Money is integer paise.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-26 21:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

_OPEN_LOAN = "returned_on IS NULL"


def _ts() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "library_books",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("author", sa.String(length=200), nullable=True),
        sa.Column("isbn", sa.String(length=20), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=True),
        sa.Column("publisher", sa.String(length=200), nullable=True),
        sa.Column("shelf", sa.String(length=50), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_ts(),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "branch_id"),
    )
    op.create_index("ix_library_books_school_id", "library_books", ["school_id"])
    op.create_index("ix_library_books_branch_id", "library_books", ["branch_id"])

    op.create_table(
        "library_copies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=False),
        sa.Column("accession_no", sa.String(length=40), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "available",
                "issued",
                "lost",
                "withdrawn",
                name="copystatus",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        *_ts(),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.ForeignKeyConstraint(
            ["book_id", "branch_id"], ["library_books.id", "library_books.branch_id"]
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("branch_id", "accession_no"),
        sa.UniqueConstraint("id", "branch_id"),
        sa.UniqueConstraint("id", "book_id"),
    )
    op.create_index("ix_library_copies_school_id", "library_copies", ["school_id"])
    op.create_index("ix_library_copies_branch_id", "library_copies", ["branch_id"])
    op.create_index("ix_library_copies_book_id", "library_copies", ["book_id"])

    op.create_table(
        "library_loans",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=False),
        sa.Column("copy_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("returned_on", sa.Date(), nullable=True),
        sa.Column(
            "outcome",
            sa.Enum("returned", "lost", name="loanoutcome", native_enum=False, length=20),
            nullable=True,
        ),
        sa.Column("fine_paise", sa.Integer(), server_default="0", nullable=False),
        sa.Column("fine_paid_on", sa.Date(), nullable=True),
        sa.Column("issued_by", sa.Integer(), nullable=False),
        sa.Column("returned_by", sa.Integer(), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.ForeignKeyConstraint(
            ["book_id", "branch_id"], ["library_books.id", "library_books.branch_id"]
        ),
        sa.ForeignKeyConstraint(
            ["copy_id", "branch_id"], ["library_copies.id", "library_copies.branch_id"]
        ),
        sa.ForeignKeyConstraint(
            ["copy_id", "book_id"], ["library_copies.id", "library_copies.book_id"]
        ),
        sa.ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["issued_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["returned_by"], ["users.id"]),
        sa.CheckConstraint(
            "(student_id IS NULL) <> (user_id IS NULL)", name="ck_library_loans_one_borrower"
        ),
        sa.CheckConstraint("due_on >= issued_on", name="ck_library_loans_dates"),
        sa.CheckConstraint("fine_paise >= 0", name="ck_library_loans_fine"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_library_loans_school_id", "library_loans", ["school_id"])
    op.create_index("ix_library_loans_branch_id", "library_loans", ["branch_id"])
    op.create_index("ix_library_loans_book_id", "library_loans", ["book_id"])
    op.create_index("ix_library_loans_student_id", "library_loans", ["student_id"])
    op.create_index("ix_library_loans_user_id", "library_loans", ["user_id"])
    op.create_index(
        "uq_library_loans_open_copy",
        "library_loans",
        ["copy_id"],
        unique=True,
        sqlite_where=sa.text(_OPEN_LOAN),
        postgresql_where=sa.text(_OPEN_LOAN),
    )


def downgrade() -> None:
    op.drop_index("uq_library_loans_open_copy", table_name="library_loans")
    op.drop_index("ix_library_loans_user_id", table_name="library_loans")
    op.drop_index("ix_library_loans_student_id", table_name="library_loans")
    op.drop_index("ix_library_loans_book_id", table_name="library_loans")
    op.drop_index("ix_library_loans_branch_id", table_name="library_loans")
    op.drop_index("ix_library_loans_school_id", table_name="library_loans")
    op.drop_table("library_loans")
    op.drop_index("ix_library_copies_book_id", table_name="library_copies")
    op.drop_index("ix_library_copies_branch_id", table_name="library_copies")
    op.drop_index("ix_library_copies_school_id", table_name="library_copies")
    op.drop_table("library_copies")
    op.drop_index("ix_library_books_branch_id", table_name="library_books")
    op.drop_index("ix_library_books_school_id", table_name="library_books")
    op.drop_table("library_books")
