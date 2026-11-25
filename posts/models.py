from typing import TYPE_CHECKING, Any, ClassVar

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from django.db.models import Q
from django.db.models.expressions import CombinedExpression
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from core.markdown import render_markdown
from universities.models import Course, University

if TYPE_CHECKING:
    from accounts.models import User

BODY_MAX_LENGTH = 10_000
# A Postgres text search config: "simple" (no stemming; there is no Albanian
# dictionary) after unaccent, so "endrra" matches "ëndrra" and "cfare" "çfarë".
SEARCH_CONFIG = "albanian_unaccent"


def search_vector() -> CombinedExpression:
    return SearchVector("title", weight="A", config=SEARCH_CONFIG) + SearchVector(
        "body", weight="B", config=SEARCH_CONFIG
    )


def visible_post_q(user: "User", prefix: str = "") -> Q:
    """The one rule that decides who can read a post, as a filter.

    Members see their own university's posts; nobody sees another university's.
    Hidden posts and posts by suspended authors are only visible to admins.
    `prefix` reaches a post through a relation (e.g. "post__"), so comments, answers
    and notifications use a plain join instead of a large IN (subquery).
    """
    if user.is_platform_admin:
        # Always true, but not an empty Q(): Django drops empty Q()s from an OR,
        # which would silently narrow "x OR visible" down to just "x".
        return Q(**{f"{prefix}pk__isnull": False})
    if user.university_id is None:
        return Q(pk__in=[])  # matches nothing
    return Q(
        **{
            f"{prefix}university_id": user.university_id,
            f"{prefix}is_hidden": False,
            f"{prefix}author__is_active": True,
        }
    )


class PostQuerySet(models.QuerySet["Post"]):
    def visible_to(self, user: "User") -> "PostQuerySet":
        return self.filter(visible_post_q(user))


class Post(models.Model):
    class Kind(models.TextChoices):
        POST = "POST", _("Post")
        QUESTION = "QUESTION", _("Question")

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="posts"
    )
    university = models.ForeignKey(University, on_delete=models.PROTECT, related_name="posts")
    course = models.ForeignKey(
        Course,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="posts",
        verbose_name=_("course"),
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.POST)
    title = models.CharField(_("title"), max_length=200, blank=True)
    body = models.TextField(_("text"), max_length=BODY_MAX_LENGTH)
    body_html = models.TextField(editable=False)  # sanitized render of `body`
    is_anonymous = models.BooleanField(_("anonymous"), default=False)
    is_hidden = models.BooleanField(_("hidden by a moderator"), default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    search_vector = SearchVectorField(null=True, editable=False)

    objects = PostQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("post")
        verbose_name_plural = _("posts")
        indexes: ClassVar = [
            # Each matches a keyset-paginated list: newest first, id as tiebreaker.
            models.Index(fields=("university", "-created_at", "-id"), name="post_feed"),
            models.Index(fields=("university", "kind", "-created_at", "-id"), name="post_by_kind"),
            models.Index(fields=("course", "-created_at", "-id"), name="post_by_course"),
            GinIndex(fields=("search_vector",), name="post_search_gin"),
        ]
        constraints: ClassVar = [
            models.CheckConstraint(
                condition=Q(is_anonymous=False) | Q(kind="QUESTION"),
                name="only_questions_can_be_anonymous",
            ),
        ]

    def __str__(self) -> str:
        return self.title or self.body[:60]

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.body_html = render_markdown(self.body)
        super().save(*args, **kwargs)
        Post.objects.filter(pk=self.pk).update(search_vector=search_vector())

    def get_absolute_url(self) -> str:
        return reverse("post_detail", args=[self.pk])

    @property
    def is_question(self) -> bool:
        return self.kind == self.Kind.QUESTION

    @property
    def was_edited(self) -> bool:
        return (self.updated_at - self.created_at).total_seconds() > 60

    def can_edit(self, user: "User") -> bool:
        return user.pk == self.author_id

    def author_visible_to(self, viewer: "User") -> bool:
        """Who may know who wrote an anonymous question.

        The author, platform admins, and verified professors who teach the
        question's course. Never other students.
        """
        if not self.is_anonymous or viewer.pk == self.author_id or viewer.is_platform_admin:
            return True
        return viewer.teaches(self.course_id)

    def can_delete(self, user: "User") -> bool:
        return user.pk == self.author_id or user.is_platform_admin


MAX_IMAGES_PER_POST = 4


class PostImage(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="posts/", width_field="width", height_field="height")
    thumbnail = models.ImageField(upload_to="posts/", blank=True)  # 640 px, for feeds
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position", "pk")
        verbose_name = _("post image")
        verbose_name_plural = _("post images")

    def __str__(self) -> str:
        return str(self.image.name)


COMMENT_MAX_LENGTH = 2000


class CommentQuerySet(models.QuerySet["Comment"]):
    def visible_to(self, user: "User") -> "CommentQuerySet":
        visible = self.filter(visible_post_q(user, "post__"))
        if user.is_platform_admin:
            return visible
        return visible.filter(is_hidden=False, author__is_active=True)


class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments"
    )
    body = models.TextField(_("comment"), max_length=COMMENT_MAX_LENGTH)
    is_hidden = models.BooleanField(_("hidden by a moderator"), default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = CommentQuerySet.as_manager()

    class Meta:
        ordering = ("created_at",)
        indexes: ClassVar = [models.Index(fields=("post", "created_at"), name="comment_by_post")]
        verbose_name = _("comment")
        verbose_name_plural = _("comments")

    def __str__(self) -> str:
        return self.body[:60]

    def can_delete(self, user: "User") -> bool:
        return user.pk == self.author_id or user.is_platform_admin


class PostReaction(models.Model):
    """A "like". One per user per post; nobody can like their own post."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="post_reactions"
    )
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="reactions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("reaction")
        verbose_name_plural = _("reactions")
        constraints: ClassVar = [
            models.UniqueConstraint(fields=("user", "post"), name="one_reaction_per_post"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} ♥ {self.post_id}"


class AnswerQuerySet(models.QuerySet["Answer"]):
    def visible_to(self, user: "User") -> "AnswerQuerySet":
        visible = self.filter(visible_post_q(user, "question__"))
        if user.is_platform_admin:
            return visible
        return visible.filter(is_hidden=False, author__is_active=True)


class Answer(models.Model):
    question = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="answers",
        limit_choices_to={"kind": "QUESTION"},
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="answers"
    )
    body = models.TextField(_("answer"), max_length=BODY_MAX_LENGTH)
    body_html = models.TextField(editable=False)
    is_accepted = models.BooleanField(_("accepted"), default=False)
    is_endorsed = models.BooleanField(_("endorsed by a professor"), default=False)
    endorsed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="endorsements",
    )
    is_hidden = models.BooleanField(_("hidden by a moderator"), default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = AnswerQuerySet.as_manager()

    class Meta:
        ordering = ("created_at",)
        indexes: ClassVar = [
            models.Index(fields=("question", "created_at"), name="answer_by_question")
        ]
        verbose_name = _("answer")
        verbose_name_plural = _("answers")
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=("question",),
                condition=Q(is_accepted=True),
                name="one_accepted_answer_per_question",
            ),
        ]

    def __str__(self) -> str:
        return self.body[:60]

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.body_html = render_markdown(self.body)
        super().save(*args, **kwargs)

    def can_delete(self, user: "User") -> bool:
        return user.pk == self.author_id or user.is_platform_admin

    def can_endorse(self, user: "User") -> bool:
        """Only a verified professor who teaches the question's course."""
        return user.teaches(self.question.course_id)


class AnswerVote(models.Model):
    """+1 or -1 on an answer. One per user per answer; never on your own answer."""

    class Value(models.IntegerChoices):
        UP = 1, _("Helpful")
        DOWN = -1, _("Not helpful")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="answer_votes"
    )
    answer = models.ForeignKey(Answer, on_delete=models.CASCADE, related_name="votes")
    value = models.SmallIntegerField(choices=Value.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("vote")
        verbose_name_plural = _("votes")
        constraints: ClassVar = [
            models.UniqueConstraint(fields=("user", "answer"), name="one_vote_per_answer"),
            models.CheckConstraint(
                condition=Q(value__in=(1, -1)), name="vote_is_plus_or_minus_one"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} {self.value:+d} answer {self.answer_id}"
