"""Access guards shared by every app."""

from collections.abc import Callable
from functools import wraps
from typing import TYPE_CHECKING, Concatenate, cast

from allauth.account.decorators import verified_email_required
from django.http import Http404, HttpRequest
from django.http.response import HttpResponseBase

if TYPE_CHECKING:
    from accounts.models import User


class AuthedRequest(HttpRequest):
    """A request that passed `verified_required`, so `.user` is a real, verified User."""

    user: "User"


def verified_required[**P](
    view: Callable[Concatenate[AuthedRequest, P], HttpResponseBase],
) -> Callable[Concatenate[HttpRequest, P], HttpResponseBase]:
    """Logged in *and* email verified. Every page with user content uses this.

    Signup already blocks unverified sign-in; this also covers accounts that got a
    session another way (e.g. the Django admin login).
    """
    return cast(
        "Callable[Concatenate[HttpRequest, P], HttpResponseBase]", verified_email_required(view)
    )


def admin_required[**P](
    view: Callable[Concatenate[AuthedRequest, P], HttpResponseBase],
) -> Callable[Concatenate[HttpRequest, P], HttpResponseBase]:
    """Platform admins only. Everyone else gets a 404, so the page isn't advertised."""

    @wraps(view)
    def wrapper(request: AuthedRequest, /, *args: P.args, **kwargs: P.kwargs) -> HttpResponseBase:
        if not request.user.is_platform_admin:
            raise Http404
        return view(request, *args, **kwargs)

    return verified_required(wrapper)
