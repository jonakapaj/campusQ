import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import ProfessorProfile, StudentProfile, User
from posts.models import Answer, Post
from tests.factories import UserFactory
from universities.models import UniversityDomain


@pytest.mark.django_db
def test_refuses_without_debug(settings: pytest.FixtureRequest) -> None:
    settings.DEBUG = False  # type: ignore[attr-defined]

    with pytest.raises(CommandError):
        call_command("seed_demo")

    assert not User.objects.exists()


@pytest.mark.django_db
def test_creates_demo_data_idempotently(settings: pytest.FixtureRequest) -> None:
    settings.DEBUG = True  # type: ignore[attr-defined]

    call_command("seed_demo")
    counts = (User.objects.count(), Post.objects.count())
    call_command("seed_demo")

    assert (User.objects.count(), Post.objects.count()) == counts
    assert UniversityDomain.objects.filter(domain="demo-ut.edu.al").exists()
    assert Post.objects.filter(is_anonymous=True).exists()
    assert Answer.objects.filter(is_accepted=True, is_endorsed=True).exists()
    assert ProfessorProfile.objects.filter(
        verified_at__isnull=False, academic_title="PROF_DR"
    ).exists()
    assert StudentProfile.objects.exclude(faculty=None).exclude(study_program="").exists()
    assert User.objects.get(email="ana.hoxha@demo-ut.edu.al").check_password("demo-fjalekalim-2026")
    assert User.objects.get(email="elira.shehu@demo-ut.edu.al").display_name == "Ëlira Shehu"


@pytest.mark.django_db
def test_reset_only_touches_demo_data(settings: pytest.FixtureRequest) -> None:
    settings.DEBUG = True  # type: ignore[attr-defined]
    real = UserFactory.create(email="jona@cit.edu.al")
    call_command("seed_demo")

    call_command("seed_demo", reset=True)

    assert User.objects.filter(pk=real.pk).exists()
    assert User.objects.filter(email__endswith="@demo-ut.edu.al").exists()  # recreated
