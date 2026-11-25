from django.contrib import messages
from django.contrib.postgres.search import TrigramWordSimilarity
from django.db import transaction
from django.db.models import Exists, F, Func, OuterRef, QuerySet, Subquery, Sum
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from core.auth import AuthedRequest, verified_required
from core.pagination import keyset_page, more_url
from core.ratelimit import MINUTE, ratelimit
from core.text import strip_accents
from notifications import services as notify
from posts.forms import AnswerForm, CommentForm, PostForm, QuestionForm
from posts.models import Answer, AnswerVote, Comment, Post, PostReaction
from posts.queries import feed_posts


def _visible_post(request: AuthedRequest, pk: int) -> Post:
    return get_object_or_404(
        Post.objects.visible_to(request.user)
        .select_related(
            "author__university", "author__professor_profile__faculty", "course", "university"
        )
        .prefetch_related("images"),
        pk=pk,
    )


def _create(request: AuthedRequest, form_class: type[PostForm], is_question: bool) -> HttpResponse:
    if request.user.university_id is None:
        messages.error(request, _("Only members of a university can post."))
        return redirect("home")
    initial = {"course": request.GET.get("course")}
    form = form_class(
        request.POST or None, request.FILES or None, author=request.user, initial=initial
    )
    if request.method == "POST" and form.is_valid():
        post = form.save()
        return redirect("post_detail", pk=post.pk)
    return render(
        request, "posts/form.html", {"form": form, "editing": False, "is_question": is_question}
    )


@verified_required
@ratelimit("post", 10, 10 * MINUTE)
def post_create(request: AuthedRequest) -> HttpResponse:
    return _create(request, PostForm, is_question=False)


@verified_required
@ratelimit("post", 10, 10 * MINUTE)
def question_create(request: AuthedRequest) -> HttpResponse:
    return _create(request, QuestionForm, is_question=True)


@verified_required
def question_list(request: AuthedRequest) -> HttpResponse:
    show = request.GET.get("show", "all")
    questions = feed_posts(request.user).filter(kind=Post.Kind.QUESTION)
    visible_answers = Answer.objects.visible_to(request.user).filter(question=OuterRef("pk"))
    if show == "unanswered":
        # NOT EXISTS stops at the first answer; counting them all was 100x slower.
        questions = questions.filter(~Exists(visible_answers))
    elif show == "unsolved":
        questions = questions.filter(~Exists(visible_answers.filter(is_accepted=True)))
    else:
        show = "all"
    page = keyset_page(questions, request.GET.get("cursor"), 20)
    next_url = more_url(page, show=show)
    context = {"items": page.items, "more_url": next_url, "show": show}
    if request.headers.get("HX-Request") == "true":
        return render(request, "core/_post_items.html", context)
    return render(request, "posts/questions.html", context)


@verified_required
def post_detail(request: AuthedRequest, pk: int) -> HttpResponse:
    post = get_object_or_404(feed_posts(request.user), pk=pk)
    context: dict[str, object] = {"post": post}
    if post.is_question:
        context["can_endorse"] = request.user.teaches(post.course_id)
        context["answers"] = answers_for(request, post)
        context["answer_form"] = AnswerForm()
    else:
        context["comments"] = (
            Comment.objects.visible_to(request.user)
            .filter(post=post)
            .select_related("author__professor_profile__faculty")
        )
        context["comment_form"] = CommentForm()
    return render(request, "posts/detail.html", context)


def answers_for(request: AuthedRequest, question: Post) -> QuerySet[Answer]:
    return (
        Answer.objects.visible_to(request.user)
        .filter(question=question)
        .select_related("author__professor_profile__faculty", "endorsed_by")
        .annotate(
            score=Coalesce(Sum("votes__value"), 0),
            my_vote=Coalesce(
                Subquery(
                    AnswerVote.objects.filter(answer=OuterRef("pk"), user=request.user).values(
                        "value"
                    )[:1]
                ),
                0,
            ),
        )
        .order_by("-is_accepted", "-is_endorsed", "-score", "created_at")
    )


@verified_required
def post_edit(request: AuthedRequest, pk: int) -> HttpResponse:
    post = _visible_post(request, pk)
    if not post.can_edit(request.user):
        raise Http404
    form_class = QuestionForm if post.is_question else PostForm
    form = form_class(request.POST or None, instance=post, author=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Saved."))
        return redirect("post_detail", pk=post.pk)
    return render(
        request,
        "posts/form.html",
        {"form": form, "editing": True, "post": post, "is_question": post.is_question},
    )


@require_POST
@verified_required
def post_delete(request: AuthedRequest, pk: int) -> HttpResponse:
    post = _visible_post(request, pk)
    if not post.can_delete(request.user):
        raise Http404
    post.delete()
    messages.success(request, _("Deleted."))
    return redirect("home")


@require_POST
@verified_required
@ratelimit("comment", 30, 10 * MINUTE)
def comment_create(request: AuthedRequest, pk: int) -> HttpResponse:
    post = _visible_post(request, pk)
    if post.is_question:
        raise Http404  # questions get answers, not comments
    form = CommentForm(request.POST)
    htmx = request.headers.get("HX-Request") == "true"
    if not form.is_valid():
        if htmx:
            return render(request, "posts/_comment_form.html", {"post": post, "comment_form": form})
        messages.error(request, _("Write something first."))
        return redirect("post_detail", pk=post.pk)
    comment = form.save(commit=False)
    comment.post = post
    comment.author = request.user
    comment.save()
    notify.comment_created(comment)
    if htmx:
        return render(
            request,
            "posts/_comment_created.html",
            {"post": post, "comment": comment, "comment_form": CommentForm()},
        )
    return redirect(f"{post.get_absolute_url()}#comment-{comment.pk}")


@require_POST
@verified_required
def comment_delete(request: AuthedRequest, pk: int) -> HttpResponse:
    comment = get_object_or_404(Comment.objects.visible_to(request.user), pk=pk)
    if not comment.can_delete(request.user):
        raise Http404
    comment.delete()
    if request.headers.get("HX-Request") == "true":
        return HttpResponse("")
    return redirect("post_detail", pk=comment.post_id)


@require_POST
@verified_required
@ratelimit("interact", 120, 10 * MINUTE)
def post_react(request: AuthedRequest, pk: int) -> HttpResponse:
    post = _visible_post(request, pk)
    if post.author_id == request.user.pk:
        raise Http404  # no liking your own post
    if request.POST.get("like") == "1":
        PostReaction.objects.get_or_create(user=request.user, post=post)
    else:
        PostReaction.objects.filter(user=request.user, post=post).delete()
    if request.headers.get("HX-Request") == "true":
        post = get_object_or_404(feed_posts(request.user), pk=pk)
        return render(request, "posts/_like.html", {"post": post})
    return redirect("post_detail", pk=post.pk)


@require_POST
@verified_required
@ratelimit("answer", 20, 10 * MINUTE)
def answer_create(request: AuthedRequest, pk: int) -> HttpResponse:
    question = _visible_post(request, pk)
    if not question.is_question:
        raise Http404
    form = AnswerForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("Write something first."))
        return redirect("post_detail", pk=question.pk)
    answer = form.save(commit=False)
    answer.question = question
    answer.author = request.user
    answer.save()
    notify.answer_created(answer)
    return redirect(f"{question.get_absolute_url()}#answer-{answer.pk}")


@require_POST
@verified_required
def answer_accept(request: AuthedRequest, pk: int) -> HttpResponse:
    answer = get_object_or_404(
        Answer.objects.visible_to(request.user).select_related("question"), pk=pk
    )
    question = answer.question
    if question.author_id != request.user.pk:
        raise Http404  # only the asker accepts
    accept = request.POST.get("accept") == "1"
    with transaction.atomic():
        # Lock the question's answers so two clicks can't leave two accepted.
        list(Answer.objects.select_for_update().filter(question=question))
        Answer.objects.filter(question=question, is_accepted=True).update(is_accepted=False)
        if accept:
            Answer.objects.filter(pk=answer.pk).update(is_accepted=True)
            notify.answer_accepted(answer)
    return redirect(f"{question.get_absolute_url()}#answer-{answer.pk}")


@require_POST
@verified_required
def answer_delete(request: AuthedRequest, pk: int) -> HttpResponse:
    answer = get_object_or_404(Answer.objects.visible_to(request.user), pk=pk)
    if not answer.can_delete(request.user):
        raise Http404
    answer.delete()
    messages.success(request, _("Deleted."))
    return redirect("post_detail", pk=answer.question_id)


@require_POST
@verified_required
@ratelimit("interact", 120, 10 * MINUTE)
def answer_vote(request: AuthedRequest, pk: int) -> HttpResponse:
    answer = get_object_or_404(
        Answer.objects.visible_to(request.user).select_related("question"), pk=pk
    )
    if answer.author_id == request.user.pk:
        raise Http404  # no voting on your own answer
    value = request.POST.get("value")
    if value in {"1", "-1"}:
        AnswerVote.objects.update_or_create(
            user=request.user, answer=answer, defaults={"value": int(value)}
        )
    else:
        AnswerVote.objects.filter(user=request.user, answer=answer).delete()
    if request.headers.get("HX-Request") == "true":
        fresh = answers_for(request, answer.question).get(pk=answer.pk)
        return render(request, "posts/_vote.html", {"answer": fresh})
    return redirect(f"{answer.question.get_absolute_url()}#answer-{answer.pk}")


@require_POST
@verified_required
def answer_endorse(request: AuthedRequest, pk: int) -> HttpResponse:
    answer = get_object_or_404(
        Answer.objects.visible_to(request.user).select_related("question"), pk=pk
    )
    if not answer.can_endorse(request.user):
        raise Http404
    if request.POST.get("endorse") == "1":
        if not answer.is_endorsed:
            notify.answer_endorsed(answer, request.user)
        answer.is_endorsed, answer.endorsed_by = True, request.user
    else:
        answer.is_endorsed, answer.endorsed_by = False, None
    answer.save(update_fields=["is_endorsed", "endorsed_by", "updated_at"])
    return redirect(f"{answer.question.get_absolute_url()}#answer-{answer.pk}")


@verified_required
def similar_questions(request: AuthedRequest) -> HttpResponse:
    """Shown under the title while asking, so people find existing answers first."""
    title = " ".join(request.GET.get("title", "").split())[:200]
    similar: list[Post] = []
    if len(title) >= 8:
        similar = list(
            Post.objects.visible_to(request.user)
            .filter(kind=Post.Kind.QUESTION)
            .annotate(
                similarity=TrigramWordSimilarity(
                    strip_accents(title), Func(F("title"), function="unaccent")
                )
            )
            .filter(similarity__gte=0.35)
            .order_by("-similarity", "-created_at")[:5]
        )
    return render(request, "posts/_similar.html", {"similar": similar})
