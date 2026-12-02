from datetime import timedelta

import pytest
from django.utils import timezone

from core.pagination import keyset_page
from posts.models import Post
from tests.factories import PostFactory, UniversityFactory, UserFactory


@pytest.mark.django_db
def test_walks_every_row_once_in_order_even_with_equal_timestamps() -> None:
    author = UserFactory.create(university=UniversityFactory.create())
    same = timezone.now()
    posts = [PostFactory.create(author=author) for _ in range(7)]
    Post.objects.filter(pk__in=[p.pk for p in posts[:4]]).update(created_at=same)
    Post.objects.filter(pk__in=[p.pk for p in posts[4:]]).update(created_at=same - timedelta(1))

    seen, cursor = [], None
    while True:
        page = keyset_page(Post.objects.all(), cursor, 3)
        seen += [p.pk for p in page.items]
        if page.next_cursor is None:
            break
        cursor = page.next_cursor

    expected = list(Post.objects.order_by("-created_at", "-pk").values_list("pk", flat=True))
    assert seen == expected


@pytest.mark.django_db
@pytest.mark.parametrize("cursor", ["", "garbage", "%%%", "MjAyNnwx", "x" * 500])
def test_bad_cursors_start_from_the_top(cursor: str) -> None:
    PostFactory.create()

    assert len(keyset_page(Post.objects.all(), cursor, 10).items) == 1
