from django.contrib import admin

from posts.models import Answer, Comment, Post, PostImage


class PostImageInline(admin.TabularInline[PostImage, Post]):
    model = PostImage
    extra = 0
    readonly_fields = ("width", "height")


@admin.register(Post)
class PostAdmin(admin.ModelAdmin[Post]):
    list_display = (
        "__str__",
        "kind",
        "author",
        "university",
        "course",
        "is_anonymous",
        "is_hidden",
        "created_at",
    )
    list_filter = ("kind", "is_hidden", "is_anonymous", "university")
    list_select_related = ("author", "university", "course")
    search_fields = ("title", "body", "author__email")
    raw_id_fields = ("author", "course")
    readonly_fields = ("body_html", "created_at", "updated_at")
    inlines = (PostImageInline,)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin[Comment]):
    list_display = ("__str__", "author", "post", "is_hidden", "created_at")
    list_filter = ("is_hidden",)
    list_select_related = ("author", "post")
    search_fields = ("body", "author__email")
    raw_id_fields = ("author", "post")


@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin[Answer]):
    list_display = ("__str__", "author", "question", "is_accepted", "is_endorsed", "is_hidden")
    list_filter = ("is_hidden", "is_accepted", "is_endorsed")
    list_select_related = ("author", "question")
    search_fields = ("body", "author__email")
    raw_id_fields = ("author", "question", "endorsed_by")
    readonly_fields = ("body_html",)
