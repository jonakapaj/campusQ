# CampusQ

A social network only for students and professors of Albanian universities.
Sign in with your university email (`.edu.al`), join your university's community,
follow courses and classmates, share posts, and ask and answer questions. Admins
verify professors, whose answers carry a **Verified Professor** badge.

The interface is in **Albanian** first, with English as a second language.

| Feed | Question with an accepted, endorsed answer | Phone |
| --- | --- | --- |
| ![Feed](docs/screenshots/feed.png) | ![Question](docs/screenshots/question.png) | ![Phone](docs/screenshots/feed-mobile.png) |

| Landing page | Anonymous question, seen by a classmate |
| --- | --- |
| ![Landing](docs/screenshots/landing.png) | ![Anonymous](docs/screenshots/anonymous-question.png) |

## Features

- **University-only signup.** Only `.edu.al` addresses (plus an admin-managed
  allowlist), confirmed with an emailed code. Unknown universities wait for an admin.
- **Communities.** University and course pages; follow courses and people.
- **Posts** with safe Markdown, code highlighting and pictures; comments and likes.
- **Q&A.** Questions, answers, votes, an accepted answer, and professor endorsements.
- **Anonymous questions.** Hidden from other students; visible to the course's
  professors and admins, so anonymity can't be abused.
- **Trust & safety.** Professor verification, reports, a moderation queue (hide,
  suspend, dismiss), per-user rate limits, account deletion.
- **Notifications** (live badge) and **search** that ignores accents
  (`endrra` finds `ëndrra`), plus similar-question suggestions while asking.
- **Events** for student associations, with "going" counts.
- **Installable** on phones (PWA), with a service worker that never caches pages.

## Architecture

A deliberately boring Django monolith: server-rendered templates, HTMX for small
interactions, Postgres for everything (data, full-text search, cache).

```mermaid
flowchart LR
    browser["Browser / phone<br/>Django templates + HTMX + Tailwind"]
    subgraph fly["Fly.io (Frankfurt)"]
        gunicorn["gunicorn<br/>Django 5.2"]
        static["WhiteNoise<br/>hashed static files"]
        volume[("Volume<br/>avatars, pictures")]
    end
    pg[("PostgreSQL 16<br/>data · full-text search · rate-limit cache")]
    brevo["Brevo SMTP<br/>verification codes, emails"]

    browser -- HTTPS --> gunicorn
    gunicorn --- static
    gunicorn -- "permission-checked /media/" --> volume
    gunicorn --> pg
    gunicorn --> brevo
```

```mermaid
flowchart TB
    accounts["accounts<br/>User, profiles, professor requests"]
    universities["universities<br/>University, domains, faculties, courses"]
    social["social<br/>follows"]
    posts["posts<br/>posts, questions, answers, comments, likes, votes"]
    moderation["moderation<br/>reports, queue"]
    notifications["notifications"]
    events["events<br/>events, attendance"]
    core["core<br/>auth guards, Markdown, images, media, rate limits, search"]

    accounts --> universities
    social --> accounts & universities
    posts --> accounts & universities
    moderation --> posts
    notifications --> posts
    events --> accounts & universities
    core --> posts
```

Rules the code is built around (details in [`CLAUDE.md`](CLAUDE.md)):

- **One read rule per model.** `Post.objects.visible_to(user)` decides who sees a
  post (your own university only; hidden and suspended content excluded). Every
  list, detail, comment, like, search result, notification and image goes through it.
- **Anonymity can't leak through templates.** Templates use
  `{% shown_author %}`, never `post.author`; tests render every page a classmate
  can reach and check the author's name, initials, photo and profile link are absent.
- **User content is never trusted.** Markdown is rendered with raw HTML off and
  sanitized with nh3; uploads are decoded and re-encoded (EXIF/GPS removed);
  uploaded files are only served after a permission check.
- **Permissions on the server.** Roles change only in `accounts/professors.py` and
  the admin; forms whitelist fields; admin pages 404 for everyone else.
- **No N+1 queries.** Feed counts use correlated subqueries; tests assert the
  query count stays flat as data grows.

## Run it locally

Requires [uv](https://docs.astral.sh/uv/), Docker, and `gettext` (`brew install gettext`).

```sh
cp .env.example .env                       # then set DJANGO_SECRET_KEY
docker compose up -d --wait                # Postgres 16
uv run python manage.py migrate
uv run python manage.py compilemessages --ignore='.venv/*'
./scripts/tailwind.sh                      # builds static/css/app.css
DJANGO_DEBUG=true uv run python manage.py seed_demo   # optional demo data
uv run python manage.py runserver
```

Demo login: `ana.hoxha@demo-ut.edu.al` / `demo-fjalekalim-2026`. Emails (codes)
print in the terminal unless you configure SMTP in `.env`.

## Quality

```sh
uv run pytest                              # 390+ tests, incl. permission and privacy tests
uv run ruff check . && uv run ruff format --check .
uv run mypy .                              # strict, with django-stubs
./scripts/check_translations.sh            # no missing or stale Albanian strings
```

CI runs all of these on every push, plus a production Docker build.

## Deploy

See [`docs/DEPLOY.md`](docs/DEPLOY.md) (Fly.io, Docker, Postgres, Brevo).

## Stack

Python 3.13 · Django 5.2 LTS · django-allauth · PostgreSQL 16 · HTMX · Tailwind CSS
· pytest · ruff · mypy (strict) · GitHub Actions · Docker · Fly.io
