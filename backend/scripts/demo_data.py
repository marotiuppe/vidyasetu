"""Fill a running app with a demo school, for product demos.

Run it by hand against a demo installation, never against one holding real records:

    python scripts/demo_data.py --url https://your-demo.onrender.com
    python scripts/demo_data.py --url ... --profile path/to/profile.json

A profile (see .claude/skills/school-demo/SKILL.md) gives the school's public details: name,
code, board, logo, branches, classes, subjects and, if the school publishes them, the names of
its principal and staff. Students, parents, marks and money are always made up, and no salary or
leave is ever recorded against a real name.
Each school needs its own code; several demo schools can share one installation.

It asks for the platform admin's sign-in and for the password the demo accounts will share
(leave it empty to have one made up). It works only through the public API (so every rule of
the app applies) and prints the demo sign-ins at the end. It needs only the standard library.
"""

import argparse
import getpass
import hashlib
import json
import os
import random
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any

DEFAULT_PROFILE: dict[str, Any] = {
    "name": "Suryodaya Demo School",
    "board": "CBSE",
    "subjects": ["English", "Marathi", "Mathematics", "Science", "Social Studies"],
    "branches": [
        {"code": "primary", "name": "Primary Branch",
         "classes": [{"name": f"Class {n}", "level": n} for n in (1, 2, 3)]},
        {"code": "secondary", "name": "Secondary Branch",
         "classes": [{"name": f"Class {n}", "level": n} for n in (6, 7, 8)]},
    ],
}
LOGO_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
              ".webp": "image/webp"}
STUDENTS_PER_CLASS = 8
STAFF_NAMES = [
    "Sunita", "Rahul", "Priya", "Manoj", "Kiran", "Vandana", "Sanjay", "Neha", "Amit",
    "Rekha", "Deepak", "Smita", "Nitin", "Anjali",
]
FIRST_NAMES = {
    "female": "Aarohi Anvi Diya Ira Kavya Meera Nisha Saanvi Tara Zoya".split(),
    "male": "Aarav Advik Dev Ishaan Kabir Neil Om Reyansh Veer Yash".split(),
}
LAST_NAMES = [
    "Bendre", "Chitale", "Dandekar", "Gokhale", "Inamdar", "Kanitkar", "Lele", "Phadke",
    "Ranade", "Sathe", "Thatte", "Vaidya",
]


class ApiFailure(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code


class Session:
    """One signed-in user."""

    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/") + "/api/v1"
        self.token: str | None = None

    def call(
        self, method: str, path: str, body: Any = None, content_type: str = "application/json"
    ) -> Any:
        """`body` is sent as JSON, except bytes, which go unchanged."""
        headers = {"Content-Type": content_type, "X-Requested-With": "XMLHttpRequest"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if body is None or isinstance(body, bytes):
            data = body
        else:
            data = json.dumps(body).encode()
        for _ in range(8):
            request = urllib.request.Request(
                self.base + path, data=data, headers=headers, method=method
            )
            try:
                with urllib.request.urlopen(request, timeout=180) as response:
                    raw = response.read()
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as error:
                if error.code == 429:  # the app's rate limit: wait and repeat
                    time.sleep(int(error.headers.get("Retry-After") or 20))
                    continue
                try:
                    payload = json.loads(error.read())
                except ValueError:
                    payload = {}
                raise ApiFailure(
                    error.code,
                    str(payload.get("code", "")),
                    f"{method} {path}: {payload.get('detail', error.reason)}",
                ) from None
        raise ApiFailure(429, "rate_limited", f"{method} {path}: still rate limited")

    def get(self, path: str) -> Any:
        return self.call("GET", path)

    def post(self, path: str, body: Any = None) -> Any:
        return self.call("POST", path, body)

    def put(self, path: str, body: Any = None) -> Any:
        return self.call("PUT", path, body)

    def login(self, identifier: str, password: str) -> None:
        result = self.post("/auth/login", {"identifier": identifier, "password": password})
        if result["mfa_required"]:
            code = input(f"Two-factor code for {identifier}: ").strip()
            result = self.post("/auth/login/mfa", {"mfa_token": result["mfa_token"], "code": code})
        self.token = result["access_token"]

    def accept_policies(self) -> None:
        for item in self.get("/consent/policies")["policies"]:
            if not item["accepted"]:
                self.post(
                    "/consent/policies/accept",
                    {"policy": item["policy"], "version": item["version"]},
                )


def new_password() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    return "Sd-" + "".join(secrets.choice(alphabet) for _ in range(11)) + "7"


def choose_password() -> str:
    """The password all demo accounts share: typed twice, or empty for a random one."""
    chosen = os.environ.get("DEMO_PASSWORD")
    if chosen is not None:
        return chosen
    while True:
        chosen = getpass.getpass("Password for the demo accounts (Enter for a random one): ")
        if not chosen:
            return ""
        if len(chosen) < 10:
            print("Use at least 10 characters.")
        elif getpass.getpass("Type it again: ") != chosen:
            print("The two entries differ.")
        else:
            return chosen


def school_days(end: date, count: int) -> list[date]:
    """The last `count` days up to `end`, without Sundays, oldest first."""
    days: list[date] = []
    day = end
    while len(days) < count:
        if day.weekday() != 6:
            days.append(day)
        day -= timedelta(days=1)
    return days[::-1]


def step(text: str) -> None:
    print(f"- {text}", flush=True)


def staff_slots(plan: dict[str, Any]) -> tuple[list[str], dict[str, str]]:
    """The staff accounts of one branch, and the published names that fill some of them."""
    published: dict[str, list[str]] = {}
    for person in plan.get("staff") or []:
        published.setdefault(person["role"], []).append(person["name"].strip())
    # One teacher per class (at least three), so the timetable has no clashes.
    count = max(3, len(plan["classes"]), len(published.get("teacher", [])))
    teachers = ["teacher"] + [f"teacher{n}" for n in range(2, count + 1)]
    named = dict(zip(teachers, published.get("teacher", []), strict=False))
    for role in ("management", "headmaster", "accountant", "clerk"):
        if role in published:
            named[role] = published[role][0]
    return ["management", "headmaster", *teachers, "accountant", "clerk"], named


def load_profile(path: str | None) -> dict[str, Any]:
    """Read and check a profile before anything is written to the app."""
    if path is None:
        return DEFAULT_PROFILE
    file = Path(path)
    try:
        profile: dict[str, Any] = json.loads(file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        sys.exit(f"Cannot read the profile: {error}")
    problems = []
    if not str(profile.get("name", "")).strip():
        problems.append("name is missing")
    branches = profile.get("branches") or []
    if not branches:
        problems.append("at least one branch is needed")
    codes = [str(b.get("code", "")) for b in branches]
    if len(set(codes)) != len(codes) or not all(re.fullmatch("[a-z0-9_-]+", c) for c in codes):
        problems.append("branch codes must be unique and use a-z, 0-9, - or _")
    total = 0
    for branch in branches:
        classes = branch.get("classes") or []
        total += len(classes) * STUDENTS_PER_CLASS
        if not str(branch.get("name", "")).strip() or not classes:
            problems.append("every branch needs a name and at least one class")
        if any(c.get("level") not in range(1, 13) or not c.get("name") for c in classes):
            problems.append("every class needs a name and a level from 1 to 12")
        roles = ("management", "headmaster", "teacher", "accountant", "clerk")
        if any(
            p.get("role") not in roles or not str(p.get("name", "")).strip()
            for p in branch.get("staff") or []
        ):
            problems.append("every staff entry needs a name and a role: " + ", ".join(roles))
    if total > 999:
        problems.append("too many classes: keep the demo under 1000 students")
    logo = profile.get("logo_file")
    if logo:
        image = file.parent / logo
        if image.suffix.lower() not in LOGO_TYPES or not image.is_file():
            problems.append("logo_file must be an existing png, jpg or webp next to the profile")
        elif image.stat().st_size > 1024 * 1024:
            problems.append("the logo must be 1 MB or smaller")
        profile["logo_file"] = str(image)
    if problems:
        sys.exit("Profile not usable: " + "; ".join(dict.fromkeys(problems)) + ".")
    profile["subjects"] = profile.get("subjects") or DEFAULT_PROFILE["subjects"]
    return profile


class Demo:
    def __init__(
        self, url: str, admin: Session, code: str, profile: dict[str, Any], password: str = ""
    ) -> None:
        self.profile = profile
        # Keeps made-up phone numbers different between the demo schools of one installation.
        self.phone_prefix = f"600{int(hashlib.sha256(code.encode()).hexdigest(), 16) % 10000:04d}"
        self.url = url
        self.admin = admin
        self.code = code
        self.chosen = bool(password)
        self.password = password or new_password()
        self.today = date.today()
        start_year = self.today.year if self.today.month >= 4 else self.today.year - 1
        self.year_start = date(start_year, 4, 1)
        self.year_end = date(start_year + 1, 3, 31)
        self.rng = random.Random(7)
        self.school_id = 0
        self.owner = Session(url)
        self.sign_ins: list[tuple[str, str]] = []

    def login_name(self, name: str) -> str:
        return f"{self.code}.{name}"

    def session(self, username: str) -> Session:
        session = Session(self.url)
        session.login(username, self.password)
        session.accept_policies()
        return session

    def setting(self, key: str, value: Any) -> None:
        self.admin.put(f"/settings/school/{key}", {"value": value, "school_id": self.school_id})

    # ------------------------------------------------------------------ school

    def school(self) -> None:
        step("school and owner")
        username = self.login_name("owner")
        school = self.admin.post(
            "/schools",
            {
                "name": self.profile["name"],
                "code": self.code,
                "board": self.profile.get("board") or "CBSE",
                "owner_email": f"{username}@example.com",
                "owner_username": username,
                "owner_full_name": "Asha Demo (Owner)",
                # A password the app refuses stops here, before anything is created.
                "owner_password": self.password,
            },
        )
        self.school_id = school["id"]
        if logo := self.profile.get("logo_file"):
            self.admin.call(
                "PUT",
                f"/schools/{self.school_id}/logo",
                Path(logo).read_bytes(),
                LOGO_TYPES[Path(logo).suffix.lower()],
            )
        # A shared demo must open straight to the screens: no forced password change or
        # two-factor setup for this made-up school.
        self.setting("security.force_password_change_new_accounts", False)
        self.setting("security.mfa_required_school_owner", False)
        # Set again now that the forced change is off, so the owner is not asked to change it.
        owner = next(u for u in self.admin.get("/users") if u["username"] == username)
        self.admin.post(f"/users/{owner['id']}/reset-password", {"new_password": self.password})
        self.owner.login(username, self.password)
        self.owner.accept_policies()
        self.sign_ins.append(("School owner", username))
        self.year_id = self.owner.post(
            "/academic-years",
            {
                "name": f"{self.year_start.year}-{str(self.year_end.year)[2:]}",
                "start_date": str(self.year_start),
                "end_date": str(self.year_end),
                "is_current": True,
            },
        )["id"]

    def user(self, name: str, full_name: str, role: str, branch_id: int) -> int:
        username = self.login_name(name)
        created = self.owner.post(
            "/users",
            {
                "username": username,
                "full_name": full_name,
                "role": role,
                "branch_id": branch_id,
                "password": self.password,
            },
        )
        return int(created["id"])

    def branches_and_staff(self) -> None:
        step("branches, classes and staff")
        self.branches: list[dict[str, Any]] = []
        person = 0
        shorts: set[str] = set()
        for number, plan in enumerate(self.profile["branches"]):
            short = plan["code"][:3]
            if short in shorts:
                short = f"{short}{number + 1}"
            shorts.add(short)
            branch_id = self.owner.post(
                "/branches", {"name": plan["name"], "code": plan["code"]}
            )["id"]
            for key in ("start_time", "end_time", "contact"):
                if value := plan.get(key):
                    self.owner.put(
                        f"/settings/branch/branch.{key}",
                        {"value": value, "branch_id": branch_id},
                    )
            branch: dict[str, Any] = {"id": branch_id, "short": short, "classes": [], "staff": {}}
            slots, named = staff_slots(plan)
            for suffix in slots:
                full_name = named.get(suffix)
                if full_name is None:
                    first_name = STAFF_NAMES[person % len(STAFF_NAMES)]
                    last_name = LAST_NAMES[(person + person // len(STAFF_NAMES)) % len(LAST_NAMES)]
                    person += 1
                    full_name = f"{first_name} {last_name}"
                branch["staff"][suffix] = self.user(
                    f"{suffix}.{short}",
                    full_name,
                    "teacher" if suffix.startswith("teacher") else suffix,
                    branch_id,
                )
            branch["teachers"] = [slot for slot in slots if slot.startswith("teacher")]
            branch["named"] = set(named)
            for item in plan["classes"]:
                class_id = self.owner.post(
                    "/classes",
                    {"name": item["name"], "level": item["level"], "branch_id": branch_id},
                )["id"]
                section_id = self.owner.post("/sections", {"class_id": class_id, "name": "A"})["id"]
                branch["classes"].append(
                    {"id": class_id, "section": section_id, "level": item["level"]}
                )
            self.branches.append(branch)
        first = self.branches[0]["short"]
        for label, suffix in [
            ("Management", "management"), ("Headmaster", "headmaster"), ("Teacher", "teacher"),
            ("Accountant", "accountant"), ("Clerk", "clerk"),
        ]:
            label = f"{label} ({self.profile['branches'][0]['name']})"
            self.sign_ins.append((label, self.login_name(f"{suffix}.{first}")))

    # ---------------------------------------------------------------- students

    def students(self) -> None:
        step("students and guardians")
        number = 0
        for branch in self.branches:
            for group in branch["classes"]:
                group["students"] = []
                for roll in range(1, STUDENTS_PER_CLASS + 1):
                    number += 1
                    gender = "female" if roll % 2 else "male"
                    last = self.rng.choice(LAST_NAMES)
                    born = date(self.year_start.year - 5 - group["level"], 1 + number % 12,
                                1 + number % 27)
                    student = self.owner.post(
                        "/students",
                        {
                            "branch_id": branch["id"],
                            "first_name": self.rng.choice(FIRST_NAMES[gender]),
                            "last_name": last,
                            "gender": gender,
                            "date_of_birth": str(born),
                            "admission_date": str(self.year_start),
                            "admission_no": f"{self.code.upper()}{number:04d}",
                            "address": "Demo address, not a real place",
                            "guardians": [
                                {
                                    "full_name": f"Demo Parent {number} {last}",
                                    "relation": "mother" if number % 2 else "father",
                                    "phone": f"{self.phone_prefix}{number:03d}",
                                    "is_primary": True,
                                    "create_login": False,
                                }
                            ],
                            "enrollment": {
                                "academic_year_id": self.year_id,
                                "class_id": group["id"],
                                "section_id": group["section"],
                                "roll_no": roll,
                            },
                            "create_student_login": False,
                        },
                    )
                    group["students"].append(student)
        child = self.branches[0]["classes"][0]["students"][0]
        parent, student = self.login_name("parent"), self.login_name("student")
        self.owner.post(
            f"/guardians/{child['guardians'][0]['id']}/login",
            {"username": parent, "password": self.password},
        )
        self.owner.post(
            f"/students/{child['id']}/login", {"username": student, "password": self.password}
        )
        self.sign_ins += [("Parent", parent), ("Student", student)]
        self.child = child

    # -------------------------------------------------------------- daily work

    def attendance(self) -> None:
        step("attendance for the last two weeks")
        days = [d for d in school_days(self.today, 12) if d >= self.year_start]
        self.setting("academic.attendance_edit_days_back", 60)
        try:
            for branch in self.branches:
                for day in days:
                    for group in branch["classes"]:
                        entries = [
                            {
                                "student_id": s["id"],
                                "status": self.rng.choices(
                                    ["present", "absent", "leave"], [90, 7, 3]
                                )[0],
                            }
                            for s in group["students"]
                        ]
                        self.owner.put(
                            "/attendance/sheet",
                            {"section_id": group["section"], "date": str(day), "entries": entries},
                        )
                    # The school owner cannot mark staff; the headmaster does.
                    branch["head"].put(
                        "/staff-attendance",
                        {
                            "date": str(day),
                            "branch_id": branch["id"],
                            "entries": [
                                {"user_id": uid, "status": "present"}
                                for suffix, uid in branch["staff"].items()
                                if suffix not in ("headmaster", "management")
                            ],
                        },
                    )
        finally:
            self.setting("academic.attendance_edit_days_back", 7)

    def fees(self) -> None:
        step("fees, invoices and payments")
        tuition = self.owner.post("/fees/heads", {"name": "Tuition fee"})["id"]
        activity = self.owner.post("/fees/heads", {"name": "Activity fee"})["id"]
        for branch in self.branches:
            for group in branch["classes"]:
                self.owner.put(
                    "/fees/structure",
                    {
                        "academic_year_id": self.year_id,
                        "class_id": group["id"],
                        "items": [
                            {"fee_head_id": tuition,
                             "amount_paise": (6000 + 500 * group["level"]) * 100},
                            {"fee_head_id": activity, "amount_paise": 1500 * 100},
                        ],
                    },
                )
            for title, due in [
                ("Term 1 fees", self.today - timedelta(days=45)),
                ("Term 2 fees", self.today + timedelta(days=30)),
            ]:
                for group in branch["classes"]:
                    self.owner.post(
                        "/fees/invoices/generate",
                        {
                            "academic_year_id": self.year_id,
                            "title": title,
                            "due_date": str(due),
                            "class_id": group["id"],
                        },
                    )
        # Most families have paid term 1, a few only part of it: the rest show up as dues.
        page = 1
        invoices: list[dict[str, Any]] = []
        while True:
            result = self.owner.get(f"/fees/invoices?page={page}&page_size=100")
            invoices += result["items"]
            if len(invoices) >= result["total"] or not result["items"]:
                break
            page += 1
        for invoice in invoices:
            if invoice["title"] != "Term 1 fees":
                continue
            chance = self.rng.random()
            if chance > 0.85:
                continue
            total = invoice["total_paise"]
            self.owner.post(
                f"/fees/invoices/{invoice['id']}/payments",
                {
                    "amount_paise": total if chance < 0.7 else total // 2,
                    "method": self.rng.choice(["cash", "upi", "bank"]),
                    "reference": "DEMO",
                    "paid_on": str(self.today - timedelta(days=self.rng.randint(0, 40))),
                },
            )

    def teaching(self) -> None:
        step("subjects, timetable, homework and exam results")
        config = self.owner
        for number, branch in enumerate(self.branches):
            query = f"?branch_id={branch['id']}"
            subjects: list[int] = []
            used: set[str] = set()
            for index, name in enumerate(self.profile["subjects"]):
                code = name[:3].upper() + (str(number + 1) if number else "")
                if code in used:
                    code = f"{code}-{index}"
                used.add(code)
                subjects.append(
                    config.post(f"/exams/subjects{query}", {"name": name, "code": code})["id"]
                )
            periods = []
            for sequence, (name, begin, end, is_break) in enumerate(
                [
                    ("Period 1", "08:00", "08:40", False), ("Period 2", "08:40", "09:20", False),
                    ("Period 3", "09:20", "10:00", False), ("Break", "10:00", "10:20", True),
                    ("Period 4", "10:20", "11:00", False), ("Period 5", "11:00", "11:40", False),
                ],
                start=1,
            ):
                period = config.post(
                    f"/timetable/periods{query}",
                    {"name": name, "sequence": sequence, "start_time": begin,
                     "end_time": end, "is_break": is_break},
                )
                if not is_break:
                    periods.append(period["id"])
            teachers = [branch["staff"][key] for key in branch["teachers"]]
            sessions: dict[str, Session] = {}
            for index, group in enumerate(branch["classes"]):
                config.put(
                    "/exams/class-subjects",
                    {"class_id": group["id"], "subject_ids": subjects},
                )
                for weekday in range(1, 7):
                    for slot, period_id in enumerate(periods):
                        config.put(
                            "/timetable/entries",
                            {
                                "section_id": group["section"],
                                "academic_year_id": self.year_id,
                                "weekday": weekday,
                                "period_id": period_id,
                                "subject_id": subjects[(index + weekday + slot) % len(subjects)],
                                # Rotating by class keeps one teacher in one room per period.
                                "teacher_id": teachers[(index + slot + weekday) % len(teachers)],
                            },
                        )
                # The teacher who takes this class in Monday's first period sets the homework.
                key = branch["teachers"][(index + 1) % len(teachers)]
                if key not in sessions:
                    sessions[key] = self.session(self.login_name(f"{key}.{branch['short']}"))
                teacher = sessions[key]
                for offset, (subject, title) in enumerate(
                    [(subjects[(index + 1) % len(subjects)], "Practice questions"),
                     (subjects[0], "Read chapter and summarise")]
                ):
                    teacher.post(
                        "/homework",
                        {
                            "section_id": group["section"],
                            "subject_id": subject,
                            "title": title,
                            "due_date": str(self.today + timedelta(days=2 + offset)),
                        },
                    )
            term = config.post(
                f"/exams/terms{query}",
                {"academic_year_id": self.year_id, "name": "Term 1", "sequence": 1,
                 "weight_percent": 100},
            )["id"]
            for name, maximum, weight in [("Unit test", 20, 20), ("Half-yearly exam", 80, 80)]:
                exam = config.post(
                    "/exams/exams",
                    {"term_id": term, "name": name, "max_marks": maximum,
                     "weight_percent": weight},
                )["id"]
                for group in branch["classes"]:
                    for subject in subjects:
                        config.put(
                            "/exams/marks",
                            {
                                "exam_id": exam,
                                "subject_id": subject,
                                "section_id": group["section"],
                                "rows": [
                                    {"student_id": s["id"],
                                     "marks": self.rng.randint(maximum * 45 // 100, maximum)}
                                    for s in group["students"]
                                ],
                            },
                        )
                config.call("PATCH", f"/exams/exams/{exam}", {"published": True})

    def office(self) -> None:
        step("notices, holidays, leave, payroll, library, enquiries and a certificate")
        for title, body, category in [
            ("Welcome to the demo", "Every person and record here is made up.", "general"),
            ("Parent-teacher meeting", "Saturday, 9 to 11 in the morning.", "event"),
            ("Annual day practice", "Practice starts next week after class.", "academic"),
        ]:
            self.owner.post(
                "/notices",
                {"title": title, "body": body, "category": category,
                 "target": {"type": "school"}},
            )
        self.owner.post(
            "/holidays", {"date": str(self.today + timedelta(days=20)), "name": "School holiday"}
        )
        leave_type = self.owner.post(
            "/staff/leave-types", {"name": "Casual leave", "days_per_year": 12, "is_paid": True}
        )["id"]
        last_month = self.today.replace(day=1) - timedelta(days=1)
        for branch in self.branches:
            for suffix, uid in branch["staff"].items():
                self.owner.put(
                    f"/staff/{uid}/profile",
                    {"employee_code": f"{self.code.upper()}-{uid}",
                     "designation": suffix.rstrip("0123456789").capitalize(),
                     "joining_date": str(date(self.year_start.year - 2, 6, 1))},
                )
                if suffix in branch["named"]:
                    continue  # never invent pay for a real person
                self.owner.put(
                    f"/staff/{uid}/salary",
                    {
                        "lines": [
                            {"name": "Basic", "kind": "earning", "amount_paise": 2_800_000},
                            {"name": "Allowance", "kind": "earning", "amount_paise": 600_000},
                            {"name": "Deductions", "kind": "deduction", "amount_paise": 180_000},
                        ]
                    },
                )
            # Leave only for a made-up teacher.
            key = next((k for k in branch["teachers"] if k not in branch["named"]), None)
            if key:
                leave_day = self.today + timedelta(days=5)
                if leave_day.weekday() == 6:
                    leave_day += timedelta(days=1)
                self.session(self.login_name(f"{key}.{branch['short']}")).post(
                    "/staff/leave",
                    {"leave_type_id": leave_type, "from_date": str(leave_day),
                     "to_date": str(leave_day), "reason": "Family function"},
                )
            run = self.owner.post(
                "/staff/payroll/runs",
                {"year": last_month.year, "month": last_month.month, "branch_id": branch["id"]},
            )
            self.owner.post(f"/staff/payroll/runs/{run['id']}/finalise")
            self.library(branch)
            for first, last in [("Riya", "Sathe"), ("Arnav", "Lele")]:
                self.owner.post(
                    "/admissions/applications",
                    {"branch_id": branch["id"], "first_name": first, "last_name": last,
                     "guardian_name": f"Demo Parent {last}",
                     "guardian_phone": f"{self.phone_prefix}999",
                     "class_id": branch["classes"][0]["id"],
                     "academic_year_id": self.year_id, "source": "enquiry"},
                )
        self.owner.post(
            "/certificates",
            {"student_id": self.child["id"], "type": "bonafide",
             "issued_on": str(self.today), "purpose": "Bank account"},
        )

    def library(self, branch: dict[str, Any]) -> None:
        borrowers = branch["classes"][0]["students"]
        titles = [
            "The Clever Sparrow", "Numbers All Around", "Our Solar System",
            "Stories from the Hills",
        ]
        for index, title in enumerate(titles):
            book = self.owner.post(
                "/library/books",
                {"title": title, "author": "Demo Author", "branch_id": branch["id"],
                 "accession_nos": [
                     f"{self.code.upper()}-{branch['short'].upper()}-{index + 1}-{n}"
                     for n in (1, 2)
                 ]},
            )
            if index < 2:
                copy_id = self.owner.get(f"/library/books/{book['id']}")["copies"][0]["id"]
                self.owner.post(
                    "/library/loans",
                    {"copy_id": copy_id, "student_id": borrowers[index]["id"]},
                )

    def run(self) -> None:
        self.school()
        self.branches_and_staff()
        for branch in self.branches:
            branch["head"] = self.session(self.login_name(f"headmaster.{branch['short']}"))
        self.students()
        self.attendance()
        self.fees()
        self.teaching()
        self.office()
        # Each demo sign-in opens straight to its screens, without the first-visit questions.
        for _, username in self.sign_ins:
            self.session(username)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a demo school with made-up people.")
    parser.add_argument("--url", default="http://127.0.0.1:8080", help="address of the app")
    parser.add_argument("--code", help="school code and sign-in prefix (overrides the profile)")
    parser.add_argument("--profile", help="JSON file with a school's public details")
    args = parser.parse_args()
    profile = load_profile(args.profile)
    args.code = args.code or profile.get("code") or "demo"
    if not re.fullmatch("[a-z0-9_-]{1,30}", args.code):
        sys.exit("The school code must be 1 to 30 characters: a-z, 0-9, - or _.")

    email = os.environ.get("DEMO_ADMIN_EMAIL") or input("Platform admin email: ").strip()
    password = os.environ.get("DEMO_ADMIN_PASSWORD") or getpass.getpass("Platform admin password: ")
    admin = Session(args.url)
    demo: Demo | None = None
    try:
        admin.login(email, password)
        admin.accept_policies()
        if any(s["code"] == args.code for s in admin.get("/schools")):
            sys.exit(
                f"A school with code '{args.code}' already exists. Nothing was changed. "
                "Use --code with another value, or start from an empty database."
            )
        demo = Demo(args.url, admin, args.code, profile, choose_password())
        demo.run()
    except ApiFailure as error:
        if error.code in ("password_change_required", "mfa_setup_required"):
            sys.exit("Sign in as the platform admin in the browser first and finish the setup.")
        sys.exit(f"Stopped: {error}")
    finally:
        if demo and demo.school_id:
            print(f"\nDemo sign-ins (school code {args.code}), one password for all of them:")
            print(f"  password: {'the one you typed' if demo.chosen else demo.password}")
            for label, username in demo.sign_ins:
                print(f"  {label:<22} {username}")


if __name__ == "__main__":
    main()
