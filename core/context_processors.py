from django.conf import settings
from django.http import HttpRequest


def flags(request: HttpRequest) -> dict[str, bool]:
    # The service worker caches static files; in development that would serve stale CSS.
    return {"service_worker_enabled": not settings.DEBUG}
