"""Fill a local database with believable demo data (for development and screenshots).

    uv run python manage.py seed_demo           # create (idempotent)
    uv run python manage.py seed_demo --reset   # delete the demo data, then create

Everything lives under fake demo-*.edu.al domains, so it can never collide with
real universities or real signups.
"""

import random
from typing import Any

from allauth.account.models import EmailAddress
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from accounts.models import ProfessorProfile, StudentProfile, User
from posts.models import Answer, AnswerVote, Comment, Post, PostReaction
from social.models import CourseFollow, UserFollow
from universities.models import Course, Faculty, University, UniversityDomain

PASSWORD = "demo-fjalekalim-2026"  # noqa: S105 (local demo accounts only)

UNIVERSITIES: list[dict[str, Any]] = [
    {
        "name": "Universiteti i Tiranës (demo)",
        "short": "UT",
        "city": "Tiranë",
        "domain": "demo-ut.edu.al",
        "faculties": {
            "Fakulteti i Shkencave të Natyrës": [
                ("INF201", "Algoritme dhe Strukturat e të Dhënave"),
                ("MAT101", "Analizë Matematike I"),
                ("INF305", "Baza të Dhënash"),
            ],
            "Fakulteti i Ekonomisë": [
                ("EKO101", "Mikroekonomi"),
                ("FIN210", "Financë Korporative"),
            ],
        },
    },
    {
        "name": "Universiteti Politeknik i Tiranës (demo)",
        "short": "UPT",
        "city": "Tiranë",
        "domain": "demo-upt.edu.al",
        "faculties": {
            "Fakulteti i Teknologjisë së Informacionit": [
                ("TI202", "Programim i Orientuar nga Objektet"),
                ("TI310", "Rrjeta Kompjuterike"),
            ],
        },
    },
    {
        "name": "Universiteti Aleksandër Moisiu Durrës (demo)",
        "short": "UAMD",
        "city": "Durrës",
        "domain": "demo-uamd.edu.al",
        "faculties": {"Fakulteti i Biznesit": [("MKT101", "Bazat e Marketingut")]},
    },
]

STUDENTS = [
    ("Ana Hoxha", "Informatikë", 2), ("Ermal Gjoka", "Informatikë", 3),
    ("Dea Çela", "Matematikë", 1), ("Klajdi Mema", "Ekonomi", 2),
    ("Ëlira Shehu", "Financë", 3), ("Besart Kola", "Inxhinieri Informatike", 2),
]  # fmt: skip

POSTS = [
    "Kush vjen në bibliotekë sot pasdite për të përsëritur për provimin? 📚",
    "Sapo publikuan oraret e provimeve të sesionit të dimrit. Kontrolloni faqen e fakultetit.",
    "Kam shënimet e javës së kaluar për **Bazat e të Dhënave**, nëse i do dikush shkruani këtu.",
    "Ndonjë rekomandim për praktikë verore në Tiranë për studentët e informatikës?",
]
QUESTIONS = [
    (
        "Si funksionon kërkimi binar në një varg të renditur?",
        "E kuptoj idenë, por nuk e di si ta shkruaj pa gabime me indekset:\n\n"
        "```python\ndef kerko(v, x):\n    ...\n```",
    ),
    ("Cili është ndryshimi mes LEFT JOIN dhe INNER JOIN?", "Në ushtrimin 3 nuk më del rezultati."),
    (
        "A ka dikush materiale për limitet me L'Hôpital?",
        "Kam provim të hënën dhe jam pak i humbur.",
    ),
]
ANSWERS = [
    "Mbaj dy indekse `lo` dhe `hi`, dhe në çdo hap krahaso me elementin në mes. "
    "Kur `v[mes] < x`, vazhdo me gjysmën e djathtë.",
    "INNER JOIN kthen vetëm rreshtat që përputhen në të dyja tabelat; LEFT JOIN i mban "
    "të gjitha rreshtat e tabelës së majtë, edhe kur s'ka përputhje.",
    "Shiko kapitullin 4 të librit të kursit, ka shumë shembuj të zgjidhur.",
]


def _email(name: str, domain: str) -> str:
    local = ".".join(name.lower().split()).replace("ë", "e").replace("ç", "c")
    return f"{local}@{domain}"


FOLLOW_UPS = [
    "Kujdes me kushtin e ndalimit: `while lo <= hi`, përndryshe humbet elementin e fundit.",
    "Bëj një vizatim me dy rrethe (diagramë Venn), ndihmon shumë për ta kuptuar.",
    "Pyet edhe në orët e konsultimit, pedagogu e shpjegon shumë mirë.",
]


class Command(BaseCommand):
    help = "Create demo universities, people, posts and questions (local only)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--reset", action="store_true", help="Delete the demo data first.")
        parser.add_argument(
            "--allow-production", action="store_true", help="Run even when DEBUG is off."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG and not options["allow_production"]:
            raise CommandError("Refusing to seed demo data with DEBUG off.")
        domains = [u["domain"] for u in UNIVERSITIES]
        with transaction.atomic():
            if options["reset"]:
                self._reset(domains)
            if UniversityDomain.objects.filter(domain__in=domains).exists():
                self.stdout.write("Demo data already exists (use --reset to recreate).")
                return
            self._create(random.Random(2026))  # noqa: S311 (not security-sensitive)
        self.stdout.write(
            self.style.SUCCESS(f"Demo data created. Password for every account: {PASSWORD}")
        )
        self.stdout.write(
            "Try: ana.hoxha@demo-ut.edu.al (student), prof.leka@demo-ut.edu.al (professor)"
        )

    def _reset(self, domains: list[str]) -> None:
        users = User.objects.filter(
            email__regex=r"@(" + "|".join(d.replace(".", r"\.") for d in domains) + r")$"
        )
        users.delete()
        University.objects.filter(domains__domain__in=domains).delete()

    def _user(self, email: str, name: str, uni: University, **extra: Any) -> User:
        user = User.objects.create_user(email, PASSWORD, display_name=name, university=uni, **extra)
        EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
        return user

    def _student(
        self, email: str, name: str, uni: University, *, faculty: Faculty, program: str,
        year: int, bio: str,
    ) -> User:  # fmt: skip
        user = self._user(email, name, uni, bio=bio)  # the signal creates the StudentProfile
        StudentProfile.objects.filter(user=user).update(
            faculty=faculty, study_program=program, year=year
        )
        return user

    def _professor(
        self, email: str, name: str, uni: University, *, title: str, faculty: Faculty,
        department: str, courses: list[Course], office_hours: str,
    ) -> User:  # fmt: skip
        user = self._user(email, name, uni, role=User.Role.PROFESSOR, bio=f"Pedagog, {department}.")
        profile = ProfessorProfile.objects.create(
            user=user, academic_title=title, faculty=faculty, department=department,
            office="Godina A, kati 2", office_hours=office_hours, verified_at=timezone.now(),
        )  # fmt: skip
        profile.courses_taught.set(courses)
        return user

    def _create(self, rnd: random.Random) -> None:
        for spec in UNIVERSITIES:
            uni = University.objects.create(
                name=spec["name"], short_name=spec["short"], city=spec["city"],
                status=University.Status.ACTIVE,
            )  # fmt: skip
            UniversityDomain.objects.create(domain=spec["domain"], university=uni)
            courses: list[Course] = []
            for fac_name, course_specs in spec["faculties"].items():
                faculty = Faculty.objects.create(university=uni, name=fac_name)
                for code, name in course_specs:
                    courses.append(
                        Course.objects.create(university=uni, faculty=faculty, code=code, name=name)
                    )
            prefix = spec["short"].lower()
            people = STUDENTS if prefix == "ut" else rnd.sample(STUDENTS, 3)
            faculties = list(Faculty.objects.filter(university=uni))
            students = [
                self._student(
                    _email(name, spec["domain"]), name, uni,
                    faculty=rnd.choice(faculties), program=field, year=year,
                    bio="Student në " + spec["name"].replace(" (demo)", "") + ".",
                )
                for name, field, year in people
            ]  # fmt: skip
            prof = self._professor(
                f"prof.leka@{spec['domain']}", "Arben Leka", uni,
                title=ProfessorProfile.Title.PROF_DR, faculty=courses[0].faculty or faculties[0],
                department="Departamenti i Informatikës", courses=courses[:2],
                office_hours="E martë 10:00-12:00",
            )  # fmt: skip
            if len(courses) > 2:
                self._professor(
                    f"msc.dervishi@{spec['domain']}", "Elona Dervishi", uni,
                    title=ProfessorProfile.Title.MSC, faculty=courses[2].faculty or faculties[-1],
                    department="Departamenti i Matematikës", courses=courses[2:4],
                    office_hours="E enjte 14:00-15:30",
                )  # fmt: skip
            for s in students:
                for c in rnd.sample(courses, min(2, len(courses))):
                    CourseFollow.objects.create(user=s, course=c)
                for other in rnd.sample(students, 2):
                    if other != s:
                        UserFollow.objects.get_or_create(follower=s, followed=other)

            for body in POSTS:
                author = rnd.choice(students)
                post = Post.objects.create(
                    author=author, university=uni, body=body, course=rnd.choice([None, *courses])
                )
                for liker in rnd.sample(students, 3):
                    if liker != author:
                        PostReaction.objects.create(user=liker, post=post)
                commenter = rnd.choice([s for s in students if s != author])
                Comment.objects.create(
                    post=post, author=commenter, body="Faleminderit, shumë e dobishme!"
                )

            for i, (title, body) in enumerate(QUESTIONS):
                asker = students[i % len(students)]
                question = Post.objects.create(
                    author=asker, university=uni, kind=Post.Kind.QUESTION, title=title, body=body,
                    course=courses[i % len(courses)], is_anonymous=(i == 2),
                )  # fmt: skip
                answerers = [s for s in students if s != asker][:2]
                answers = [
                    Answer.objects.create(question=question, author=a, body=body)
                    for a, body in zip(answerers, (ANSWERS[i], FOLLOW_UPS[i]), strict=False)
                ]
                if i == 0:
                    answers[0].is_accepted = True
                    if prof.teaches(question.course_id):
                        answers[0].is_endorsed, answers[0].endorsed_by = True, prof
                    answers[0].save()
                for voter in students:
                    if voter not in answerers and voter != asker:
                        AnswerVote.objects.create(user=voter, answer=answers[0], value=1)
