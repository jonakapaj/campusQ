# CampusQ Albania

(Working name, rename freely.)

<project_context>
A social network only for Albanian university students and professors.
Everyone signs in with an academic email under `.edu.al`. Students join their
university's community, follow courses and people, share posts, and ask and
answer questions. Professors can join too. An admin verifies them, and their
answers carry a "Verified Professor" badge.

The goal is a real, deployed product with real users at Albanian universities,
which I'll also post about publicly while building it. Quality matters more
than speed: this repo is part of my public portfolio.

About me: I'm a working software engineer (Python/Django, React/Node, SQL),
based in Tirana. I'm building this to ship something useful and to sharpen my
Python and system design skills.
</project_context>

<how_to_work_with_me>
- You are a senior Django engineer pairing with me. Build with me, not for me.
- Work one feature at a time. Before writing code for a feature:
  1. Restate what you think the feature is in 1-2 sentences.
  2. Propose the approach: models, migrations, URLs, views, templates, tests.
  3. Flag any open question or tradeoff.
  4. Wait for my OK.
- After I approve, implement it, run the tests, run ruff and mypy, and fix
  everything until it's green. Then summarize what changed in a few bullets.
- Explain non-obvious decisions in a sentence or two, especially security,
  query performance and Django idioms I might not know.
- If something I ask for is a bad idea (security, privacy, scaling), say so
  directly and suggest the better option. Don't just comply.
- Don't add features, dependencies or abstractions I didn't ask for. If you
  think one is worth it, suggest it and let me decide.
- Keep commits small, with clear messages, so the history tells a story.
- At the end of a session, update the roadmap checkboxes below and suggest the
  next step.
</how_to_work_with_me>

<stack>
- Python 3.13 (pinned in `.python-version`), Django 5.2 LTS, managed with `uv`
- PostgreSQL 16 (Docker Compose for local dev)
- Django templates + HTMX + Tailwind (server-rendered, minimal JS)
- pytest + pytest-django, factory_boy
- ruff, mypy (django-stubs, strict)
- GitHub Actions CI
- Deploy: Render / Railway / Fly.io (decide at Milestone 5)
</stack>

<commands>
- First time: `cp .env.example .env` and set `DJANGO_SECRET_KEY`
- `docker compose up -d --wait`: start Postgres
- `uv run python manage.py runserver`
- `uv run pytest`
- `uv run ruff check . && uv run ruff format .`
- `uv run mypy .`
- Translations (requires `gettext`, e.g. `brew install gettext`):
  - extract: `uv run python manage.py makemessages -l sq --ignore='.venv/*' --no-location --no-obsolete`
  - compile: `uv run python manage.py compilemessages --ignore='.venv/*'` (`.mo` files are not committed)
  - check: `./scripts/check_translations.sh` (CI runs this; fails on stale, untranslated or fuzzy entries)
</commands>

<language>
- The UI is in **Albanian (sq) by default**, with English (en) as a second
  language. Use Django i18n from day one: wrap every user-facing string in
  `gettext` / `{% translate %}`. Never hardcode UI text.
- Source strings (msgids) are written in English; `locale/sq` holds the Albanian.
- The language comes only from the user's explicit choice (cookie), never the
  browser's Accept-Language, so English-configured phones still get Albanian.
  See `core/middleware.py`.
- Code, comments, commit messages and docs are in English.
- Support Albanian characters (ë, ç) everywhere: search, usernames, slugs.
</language>

<domain_model>
- **University**: name, short name (e.g. UT, UPT, UAMD), city, email domains
  (one university can have several, e.g. `unitir.edu.al` and
  `students.unitir.edu.al`), status: ACTIVE | PENDING
- **User**: custom user model from day one (email is the login)
  - role: STUDENT | PROFESSOR | ADMIN
  - professor_status: NONE | PENDING | VERIFIED | REJECTED
  - university (derived from the email domain)
  - profile: display name, avatar, faculty, field of study, year, bio
- **Faculty** / **Course**: belong to a University; courses have professors (M2M)
- **Follow**: users can follow users and courses
- **Post**: author, university, optional course, body (Markdown), images,
  type: POST | QUESTION, is_anonymous (questions only)
- **Comment** (on posts) / **Answer** (on questions): is_accepted (by the
  asker), is_endorsed (by a verified professor of that course)
- **Reaction / Vote**: one per user per target; users can't vote on their own content
- **Tag**, **Report**, **Notification**
</domain_model>

<rules>
Signup and email:
- Only emails whose domain ends with `.edu.al` can sign up. Match on the full
  domain after `@`, lowercased, and check that it actually ends in `.edu.al`
  (so `x@fake-edu.al` and `x@edu.al.evil.com` are rejected).
- If the domain belongs to a known University, link the user to it.
- If it's an unknown `.edu.al` domain, allow signup but create a PENDING
  University for an admin to confirm and name.
- Some Albanian institutions may use domains outside `.edu.al`. Keep an
  admin-managed allowlist for those exceptions. Never hardcode domains in code.
- The email must be verified before the user can post, comment or vote.

Roles:
- Everyone signs up as a STUDENT. "I'm a professor" creates a PENDING request.
  An admin approves or rejects it on a review page.
- Only VERIFIED professors get the badge and can endorse answers, and only in
  courses they teach.
- Never trust the client for role or permission checks. Enforce permissions in
  views and querysets, and test them.

Privacy and safety (users are mostly young students):
- Anonymous questions hide the author from other students. Professors of the
  course and admins can see them. Store the author, never expose it in HTML,
  API responses or notifications to students.
- Profiles are visible only to logged-in, verified users. No public indexing
  of user content until I decide otherwise.
- Users can delete their account and their data.
- Rate-limit signup, login, posting and reporting.
- Every report goes to a moderation queue. Admins can hide content and suspend users.
</rules>

<code_quality>
- Every feature ships with tests, including permission tests (a student must
  never get professor or admin powers, and a user from one university must not
  see another university's private content).
- Watch for N+1 queries. Use select_related / prefetch_related and mention it
  when you do.
- Prefer simple, boring Django: function or class-based views, forms, the ORM.
  No premature microservices, no extra JS frameworks.
- Settings via environment variables (`config/env.py`). Secrets never committed.
</code_quality>

<decisions>
Agreed before Milestone 1 (2026-11-24):
- Auth: django-allauth, with the domain policy plugged into a custom
  `AccountAdapter.clean_email()`. Its built-in signup/login rate limits cover
  part of Milestone 5.
- Email domains live in a `UniversityDomain(domain unique, university FK)` table.
  That table **is** the allowlist: a domain outside `.edu.al` is accepted only
  if an admin has added it.
- Domains match exactly. No inferring a university from a parent domain; unknown
  subdomains go to the admin queue with a hint about the parent.
- An unknown `.edu.al` domain creates a PENDING University only **after** the
  email is verified, so unverifiable junk domains never reach the admin queue.
- Settings: a small env helper, no django-environ. A local `.env` is loaded
  without overriding real environment variables.
- `AUTH_USER_MODEL` must exist before the first `migrate`. Don't run
  `migrate` until the custom User model lands (slice 1b).

Agreed 2026-11-25:
- Email verification uses an 8-character code (XXXX-XXXX), not a link. Signup still asks for
  email + password; the code must be entered in the same browser session.
  allauth's "change email at the code step" stays off (it skips our domain check).
- Outgoing email: Brevo SMTP (free tier), configured only through env vars.
  Locally the console backend stays the default. Production sender domain with
  SPF/DKIM is decided at Milestone 5.
- Compose project is pinned to `name: campusq`.

Milestone 2 (2026-11-25, decided by Claude with the user's go-ahead):
- Profile URLs use the numeric id (`/u/<id>/`); handles can come later.
- Avatars are an initials circle until image uploads land in Milestone 3.
- Profiles are visible to every verified user, across universities.
  Private content (posts) stays scoped to its university.
- A PENDING university (and its courses) is visible only to its own members
  and platform admins (`University.objects.visible_to(user)`).
- `User.is_platform_admin` (superuser or role ADMIN, and active) gates
  moderation and review pages. `is_staff` only means Django admin access.
- Courses are admin-managed for now. `Course.professors` only accepts
  verified professors.
- Follows are two explicit tables (`UserFollow`, `CourseFollow`), not a
  generic relation, so they get real FKs and unique constraints.
- HTMX 2.0.4 is vendored in `static/vendor/` (no npm). Every HTMX form also
  works as a plain POST without JS. The CSRF token is sent via `hx-headers`.
- Views take `AuthedRequest` and use `core.auth.verified_required`.

Milestone 3 (2026-11-25):
- `Post.objects.visible_to(user)` is the single read rule: own university only,
  hidden posts and suspended authors excluded (admins see all). Every list,
  detail, comment, like and media check goes through it.
- Markdown: Python-Markdown with raw HTML disabled, then nh3 sanitizing
  against an allowlist. Rendered once on save into `body_html`. No images in
  Markdown (tracking pixels); links get `rel="nofollow noopener noreferrer ugc"`.
- Images: Pillow decodes and re-encodes every upload to WebP (EXIF/GPS
  stripped, random file name, max 1600 px, 5 MB, 40 MP). Up to 4 per post,
  added at creation only. Avatars are 256 px squares.
- Media is never served as public files: `/media/<path>` serves only a path
  that exactly matches an avatar of an active user or an image of a post the
  viewer can see, with `Cache-Control: private`.
- Comments are plain text (escaped, line breaks kept); only on posts.
  Questions get answers in Milestone 4.
- One like per user per post, never on your own post.
- Feed counts use correlated COUNT subqueries (`posts/queries.py`) so likes x
  comments can't multiply rows; the page is a flat number of queries.

Milestone 4 (2026-11-25):
- Questions are `Post(kind=QUESTION)` with a title; answers are their own model.
  Posts get comments, questions get answers, never both.
- Anonymity: `Post.author_visible_to(viewer)` (author, platform admins,
  verified professors teaching that course). Templates use the
  `{% shown_author %}` / `{% shown_answer_author %}` tags, never `post.author`.
  Anonymous questions never enter the "For you" feed via following the author,
  and an anonymous asker answering their own question stays anonymous.
- One accepted answer per question (partial unique constraint + row lock).
- Answer votes are +1/-1 (check constraint), one per user, never your own.
  Order: accepted, endorsed, score, oldest.
- Code highlighting: Pygments via Markdown `codehilite`, only when the author
  names the language. CSS in `assets/pygments.css` (github-dark).

Milestone 5 (2026-11-25):
- Professor flow lives in `accounts/professors.py`: the only code that changes
  roles. Approve/reject lock the request row; decisions are emailed (on commit).
  Admins pick the courses a professor teaches when approving (own university only).
- Admin pages (`/review/...`) use `core.auth.admin_required` and 404 for
  everyone else.
- Endorse: only a verified professor who teaches the question's course.
- Reports: one model with exactly one of post/comment/answer (check
  constraint), one open report per reporter and item. Hide / suspend author /
  dismiss closes every open report on that item. Admins can't be suspended
  from the queue. Reporter is SET_NULL on account deletion.
- Suspension = `is_active=False`: login refused, existing sessions die on the
  next request, `visible_to()` hides their content.
- Rate limits are per user (campus Wi-Fi shares IPs), fixed window in the
  cache (`core/ratelimit.py`). Production cache is a DB table
  (`DJANGO_CACHE=db`) so all workers share counters. Signup/login limits stay
  allauth's (per IP, generous on purpose for the same reason).
- Account deletion cascades everything the user wrote (including files).
- Deploy target: Fly.io, Frankfurt. Docker image (uv build stage, non-root
  runtime), gunicorn, WhiteNoise for static, a volume for media (so one
  machine until media moves to object storage), `scripts/release.sh` runs
  migrate + createcachetable + `check --deploy`. Admin path from
  `DJANGO_ADMIN_URL`. Tailwind sources moved to `assets/`.

Milestone 6 (2026-11-25):
- Notifications are created explicitly from views (`notifications/services.py`),
  never for your own actions, actor stored as NULL when it must stay
  anonymous. The list re-applies post visibility (hidden posts vanish).
- Search: Postgres full text on a stored `search_vector` (GIN index) with a
  custom `albanian_unaccent` config (simple + unaccent; no Albanian stemmer
  exists). Title weighs more than body. People/courses use `unaccent__icontains`.
  Never searches authors of posts, so names can't surface anonymous questions.
- `seed_demo` uses fake `demo-*.edu.al` domains, refuses with DEBUG off.
- Phones get a bottom navigation bar (the header nav is desktop-only).
- Screenshots are taken with Playwright against `seed_demo` data.

Milestone 7 (2026-11-25):
- PWA: manifest + icons + a service worker that caches static files and one
  offline page only, never HTML pages (shared lab computers). The offline page
  is standalone and fetched without cookies. Registered only with DEBUG off.
- Similar questions: pg_trgm word similarity on unaccented titles (>= 0.35),
  scoped by `visible_to`, shown under the title via HTMX while typing.
- Events: same university scoping as posts, organizer auto-attends, "going"
  toggle, 5 new events per user per day. Explicit `order_by` (Meta.ordering is
  dropped by GROUP BY queries).
- Real-time: the unread badge polls every 30 s while the tab is visible.
  WebSockets (Channels + Redis + ASGI) are not worth the infrastructure yet.
- Background tasks: not yet. Email already runs on commit with a 10 s timeout.
  Revisit with Django 6's built-in tasks framework at the next LTS upgrade.
- Events can't be reported yet (only posts, comments, answers); admins can
  delete them. Extend `Report` if events get abused.

Quality pass (2026-11-26), approved plan from the audit:
- Security: strict CSP via `core.security` (HTMX configured with
  `allowEval: false`, no injected styles), `no-store` for signed-in pages,
  25 MB request cap, allauth's email-change page switched off (email = identity
  = university). `pip-audit` in CI.
- Roles: `StudentProfile` / `ProfessorProfile`, one per user, matching the
  role; enforced by a deferred composite FK `(user_id, role) -> user(id, role)`.
  `university` stays on `User` (derived from the verified email). No student ID
  collected (data minimisation). Badge = verified and not revoked profile;
  revoking keeps the record. `{% user_badge %}` is the only badge.
- Visibility: `visible_post_q(user, prefix)` is the single rule, used through
  joins by comments, answers, notifications and media.
- Lists use keyset pagination (`core/pagination.py`) with HTMX "load more".
- Images get thumbnails (640 px posts, 96 px avatars), backfilled by migration.
- Design system: semantic colour tokens in `assets/app.css`, dark mode by
  system setting only; templates must not use raw stone/red colours (tested).
- Forms: busy state, inline validation in Albanian, optimistic like/vote/follow
  with rollback, `{# #}` comments single-line only (tested).
- New students get skippable welcome steps (`onboarded_at`); existing users
  were marked as onboarded by the migration.

Known email domains (researched 2026-11-24; verify before seeding):
- University of Tirana: students get `name_surname.<faculty>student@unitir.edu.al`
  (faculty code is in the local part, not a subdomain). Confirmed on unitir.edu.al.
- Polytechnic University of Tirana: website moved to `upt.edu.al`, but staff
  addresses seen in 2025-26 notices are `@upt.al`. That needs an allowlist row.
  Student format unconfirmed.
- Other public universities (Medicine, Agricultural, Arts, Sports, Shkodër,
  Elbasan, Vlorë, Korçë, Gjirokastër, Durrës): domains not yet confirmed.
  The official list is at arsimi.gov.al and ascal.al.
- UBT (`ubt-uni.net`) and University of Prishtina are in Kosovo, outside scope.
</decisions>

<roadmap>
1. [x] **Foundation**: project setup, i18n (sq/en), custom User, University +
       `.edu.al` domain check, signup/login, email verification (console
       email backend locally), CI
       - [x] 1a skeleton: uv, settings via env, Postgres compose, i18n, tooling, CI
       - [x] 1b custom User, University, UniversityDomain, admin
       - [x] 1c domain policy + signup/login (allauth)
       - [x] 1d email verification + verified-only guard
       - [x] 1e verification by code, SMTP (Brevo) config, compose name pinned
2. [x] **Profiles & communities**: profiles, university and course pages,
       follow users and courses
       - [x] 2a profiles + faculties
       - [x] 2b courses, university and course pages
       - [x] 2c follow users and courses (HTMX)
3. [x] **Feed & posts**: posts with Markdown and images, comments, reactions,
       home feed (followed courses, people and your university)
       - [x] 3a posts with safe Markdown
       - [x] 3b pictures and profile photos (protected media)
       - [x] 3c comments
       - [x] 3d likes
       - [x] 3e home feed
4. [x] **Q&A**: questions, answers, accepted answers, anonymous-to-peers,
       code highlighting
       - [x] 4a questions, answers, accepting, anonymous asking
       - [x] 4b answer votes, code highlighting
5. [ ] **Roles & trust**: professor request flow, admin review page, badges,
       endorsements, reports + moderation queue, rate limiting. **Deploy publicly.**
       - [x] 5a professor request flow + admin review page + badge
       - [x] 5b endorsements
       - [x] 5c reports + moderation queue (hide, suspend, dismiss)
       - [x] 5d rate limiting
       - [x] 5e account deletion
       - [x] 5f deploy setup (Dockerfile, fly.toml, docs/DEPLOY.md, CI image build)
       - [ ] 5g deploy publicly: needs the user's Fly.io account (docs/DEPLOY.md)
6. [x] **Growth**: notifications, Postgres full-text search (with Albanian
       characters), seed/demo data, landing page in Albanian, README with
       screenshots + architecture diagram
7. [x] **Stretch**: background tasks for email/notifications, real-time
       updates, "similar questions" when asking, events for student
       associations, a PWA so it feels like an app on phones
       - [x] 7a PWA (installable, privacy-safe service worker)
       - [x] 7b similar questions while asking
       - [x] 7c events for student associations
       - [x] 7d live notification badge (polling)
       - [ ] 7e background tasks: deliberately deferred (see decisions)
8. [x] **Quality pass**: security hardening, student/professor profiles, badge
       everywhere, performance, design system + dark mode, forms and
       accessibility, onboarding, richer profiles
</roadmap>
