from typing import Any

from django import template

from accounts.models import User
from posts.models import Answer, Post

register = template.Library()


@register.simple_tag(takes_context=True)
def shown_author(context: dict[str, Any], post: Post) -> User | None:
    """The author to display, or None when the viewer must not know it.

    Templates must use this (`{% shown_author post as author %}`) and never
    `post.author` directly, so anonymity can't leak through a forgotten check.
    """
    viewer = context["request"].user
    return post.author if post.author_visible_to(viewer) else None


@register.simple_tag(takes_context=True)
def shown_answer_author(context: dict[str, Any], answer: Answer, question: Post) -> User | None:
    """An anonymous asker who answers their own question stays anonymous too."""
    if answer.author_id == question.author_id:
        return shown_author(context, question)
    return answer.author
