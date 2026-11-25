"""Create notifications. Called explicitly from the views that cause them.

Rules: never notify yourself, and never reveal an anonymous asker (the actor is
stored as None instead).
"""

from accounts.models import User
from notifications.models import Notification
from posts.models import Answer, Comment


def comment_created(comment: Comment) -> None:
    post = comment.post
    if comment.author_id != post.author_id:
        Notification.objects.create(
            recipient_id=post.author_id,
            kind=Notification.Kind.COMMENT,
            actor=comment.author,
            post=post,
            comment=comment,
        )


def answer_created(answer: Answer) -> None:
    question = answer.question
    if answer.author_id != question.author_id:
        Notification.objects.create(
            recipient_id=question.author_id,
            kind=Notification.Kind.ANSWER,
            actor=answer.author,
            post=question,
            answer=answer,
        )


def answer_accepted(answer: Answer) -> None:
    question = answer.question
    if answer.author_id != question.author_id:
        Notification.objects.create(
            recipient_id=answer.author_id,
            kind=Notification.Kind.ACCEPTED,
            actor=None if question.is_anonymous else question.author,
            post=question,
            answer=answer,
        )


def answer_endorsed(answer: Answer, professor: User) -> None:
    if answer.author_id != professor.pk:
        Notification.objects.create(
            recipient_id=answer.author_id,
            kind=Notification.Kind.ENDORSED,
            actor=professor,
            post=answer.question,
            answer=answer,
        )


def followed(follower: User, followed_user: User) -> None:
    # One per follower: re-following doesn't spam the same person.
    Notification.objects.get_or_create(
        recipient=followed_user, kind=Notification.Kind.FOLLOW, actor=follower
    )
