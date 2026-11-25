from typing import Any, ClassVar

from django import forms
from django.urls import reverse
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from accounts.models import User
from core.forms import MultipleFileField
from core.images import post_image_variants
from posts.models import MAX_IMAGES_PER_POST, Answer, Comment, Post, PostImage
from universities.models import Course


class PostForm(forms.ModelForm[Post]):
    autofocus_field = "body"
    images = MultipleFileField(
        label=_("Pictures (optional)"),
        required=False,
        help_text=_("Up to 4 JPEG, PNG or WebP images, 5 MB each. Location data is removed."),
    )

    class Meta:
        model = Post
        fields: tuple[str, ...] = ("course", "body")
        labels: ClassVar[dict[str, Promise]] = {
            "course": _("Course (optional)"),
            "body": _("What's on your mind?"),
        }
        help_texts: ClassVar[dict[str, Promise]] = {
            "body": _("Markdown works: **bold**, *italic*, `code`, lists and links."),
        }
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "body": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args: Any, author: User, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.author = author
        self.processed_images: list[Any] = []
        if self.instance.pk is not None:
            del self.fields["images"]  # pictures are added when posting, not on edit
        elif not self.is_bound:
            self.fields[self.autofocus_field].widget.attrs["autofocus"] = True
        course = self.fields["course"]
        if isinstance(course, forms.ModelChoiceField):
            # Only courses of the author's university; anything else is an invalid choice.
            course.queryset = Course.objects.filter(university=author.university).order_by("name")
            course.empty_label = _("No course")

    def clean_body(self) -> str:
        body: str = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError(_("Write something first."))
        return body

    def clean_images(self) -> list[Any]:
        files: list[Any] = self.cleaned_data.get("images") or []
        if len(files) > MAX_IMAGES_PER_POST:
            raise forms.ValidationError(_("You can add at most 4 pictures."))
        self.processed_images = [post_image_variants(f) for f in files]
        return files

    def save(self, commit: bool = True) -> Post:
        post = super().save(commit=False)
        if post.pk is None:
            # Server-side only: the author and university never come from the form.
            post.author = self.author
            if self.author.university is None:
                raise ValueError("Only members of a university can post")
            post.university = self.author.university
        if commit:
            post.save()
            self.save_m2m()
            for position, (full, thumb) in enumerate(self.processed_images):
                PostImage.objects.create(post=post, image=full, thumbnail=thumb, position=position)
        return post


class CommentForm(forms.ModelForm[Comment]):
    class Meta:
        model = Comment
        fields = ("body",)
        labels: ClassVar[dict[str, Promise]] = {"body": _("Write a comment")}
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "body": forms.Textarea(attrs={"rows": 2}),
        }

    def clean_body(self) -> str:
        body: str = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError(_("Write something first."))
        return body


class QuestionForm(PostForm):
    autofocus_field = "title"

    class Meta(PostForm.Meta):
        fields = ("title", "course", "body", "is_anonymous")
        labels: ClassVar[dict[str, Promise]] = {
            "title": _("Your question"),
            "course": _("Course (optional)"),
            "body": _("Details"),
            "is_anonymous": _("Ask anonymously"),
        }
        help_texts: ClassVar[dict[str, Promise]] = {
            "title": _('One clear sentence, e.g. "How do I prove this limit?"'),
            "body": _("Markdown works, including ```code blocks```."),
            "is_anonymous": _(
                "Other students won't see your name. Professors of the course and "
                "CampusQ admins still can."
            ),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["title"].required = True  # blank on the model (posts have none)
        if self.instance.pk is None:
            # While typing, HTMX shows similar existing questions under the title.
            self.fields["title"].widget.attrs.update(
                {
                    "hx-get": reverse("similar_questions"),
                    "hx-trigger": "input changed delay:400ms",
                    "hx-target": "#similar-questions",
                    "hx-sync": "this:replace",
                    "name": "title",
                }
            )

    def clean_title(self) -> str:
        title: str = " ".join(self.cleaned_data["title"].split())
        if not title:
            raise forms.ValidationError(_("Write your question."))
        return title

    def save(self, commit: bool = True) -> Post:
        self.instance.kind = Post.Kind.QUESTION
        return super().save(commit=commit)


class AnswerForm(forms.ModelForm[Answer]):
    class Meta:
        model = Answer
        fields = ("body",)
        labels: ClassVar[dict[str, Promise]] = {"body": _("Your answer")}
        help_texts: ClassVar[dict[str, Promise]] = {
            "body": _("Markdown works, including ```code blocks```."),
        }
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "body": forms.Textarea(attrs={"rows": 5}),
        }

    def clean_body(self) -> str:
        body: str = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError(_("Write something first."))
        return body
