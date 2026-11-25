"""Every write endpoint, called by a signed-in user from ANOTHER university.

Each must answer 404 (the object doesn't exist for them) and change nothing.
"""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from events.models import Event, EventAttendance
from moderation.models import Report
from posts.models import Answer, AnswerVote, Comment, Post, PostReaction
from tests.factories import CourseFactory, PostFactory, UniversityFactory, UserFactory, professor


@pytest.fixture
def world(db: None) -> dict[str, object]:
    uni = UniversityFactory.create()
    owner = UserFactory.create(university=uni)
    course = CourseFactory.create(university=uni)
    post = PostFactory.create(author=owner, course=course)
    question = PostFactory.create(author=owner, kind=Post.Kind.QUESTION, title="?", course=course)
    comment = Comment.objects.create(post=post, author=owner, body="c")
    answer = Answer.objects.create(
        question=question, author=UserFactory.create(university=uni), body="a"
    )
    event = Event.objects.create(
        university=uni,
        organizer=owner,
        title="e",
        location="l",
        starts_at=timezone.now() + timedelta(days=1),
    )
    return {
        "post": post,
        "question": question,
        "comment": comment,
        "answer": answer,
        "event": event,
    }


def snapshot() -> tuple[object, ...]:
    return (
        list(Post.objects.values_list("pk", "body", "is_hidden").order_by("pk")),
        Comment.objects.count(),
        Answer.objects.count(),
        PostReaction.objects.count(),
        AnswerVote.objects.count(),
        Report.objects.count(),
        Event.objects.count(),
        EventAttendance.objects.count(),
        list(Answer.objects.values_list("is_accepted", "is_endorsed").order_by("pk")),
    )


ENDPOINTS = [
    ("post_edit", "post", {"body": "hacked"}),
    ("post_delete", "post", {}),
    ("post_react", "post", {"like": "1"}),
    ("comment_create", "post", {"body": "hi"}),
    ("comment_delete", "comment", {}),
    ("answer_create", "question", {"body": "hi"}),
    ("answer_accept", "answer", {"accept": "1"}),
    ("answer_vote", "answer", {"value": "1"}),
    ("answer_endorse", "answer", {"endorse": "1"}),
    ("answer_delete", "answer", {}),
    ("event_attend", "event", {"going": "1"}),
    ("event_delete", "event", {}),
]


@pytest.mark.parametrize(("name", "target", "data"), ENDPOINTS)
@pytest.mark.parametrize("who", ["student", "verified professor"])
def test_outsiders_get_404_and_change_nothing(
    client: Client, world: dict[str, object], name: str, target: str, data: dict[str, str], who: str
) -> None:
    other_uni = UniversityFactory.create()
    outsider = (
        UserFactory.create(university=other_uni)
        if who == "student"
        else professor(university=other_uni)
    )
    client.force_login(outsider)
    before = snapshot()

    response = client.post(reverse(name, args=[world[target].pk]), data)  # type: ignore[attr-defined]

    assert response.status_code == 404
    assert snapshot() == before


@pytest.mark.parametrize("kind", ["post", "comment", "answer"])
def test_outsiders_cannot_report(client: Client, world: dict[str, object], kind: str) -> None:
    client.force_login(UserFactory.create(university=UniversityFactory.create()))
    target = {"post": world["post"], "comment": world["comment"], "answer": world["answer"]}[kind]

    response = client.post(reverse("report", args=[kind, target.pk]), {"reason": "SPAM"})  # type: ignore[attr-defined]

    assert response.status_code == 404
    assert not Report.objects.exists()


@pytest.mark.parametrize("name", ["moderation_act", "review_decide"])
def test_non_admins_cannot_hit_admin_actions_with_any_id(
    client: Client, world: dict[str, object], name: str
) -> None:
    client.force_login(professor())
    for pk in (1, 2, 999):
        assert client.post(reverse(name, args=[pk]), {"action": "hide"}).status_code == 404
