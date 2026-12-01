# Deploying CampusQ to Fly.io

The app ships as a plain Docker image (`Dockerfile`), so any container host works.
These steps use [Fly.io](https://fly.io) (Frankfurt region, closest to Tirana).

## Once

1. Install the CLI and sign in: `brew install flyctl && fly auth login`
2. Create the app without deploying. Pick a name; if it isn't `campusq`, change
   `app`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` and the health check
   `Host` in `fly.toml`:

   ```sh
   fly launch --no-deploy --copy-config --name campusq --region fra
   ```

3. A Postgres 16 database. Either Fly's managed Postgres, or any provider that
   gives you a `postgres://` URL (e.g. Neon, in the EU region). The URL becomes a
   secret below.
4. A volume for uploaded media (avatars, pictures):

   ```sh
   fly volumes create campusq_media --region fra --size 1
   ```

5. Secrets (never in `fly.toml` or git):

   ```sh
   fly secrets set \
     DJANGO_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')" \
     DATABASE_URL="postgres://..." \
     DJANGO_ADMIN_URL="some-private-path/" \
     DJANGO_EMAIL_HOST_USER="...@smtp-brevo.com" \
     DJANGO_EMAIL_HOST_PASSWORD="<a production Brevo SMTP key, not your dev one>" \
     DJANGO_DEFAULT_FROM_EMAIL="CampusQ <noreply@your-domain>"
   ```

## Every deploy

```sh
fly deploy
```

`scripts/release.sh` runs first: migrations, the cache table and
`manage.py check --deploy`. If any of them fail, the old version keeps running.

## After the first deploy

- Create your admin account: `fly ssh console -C "python manage.py createsuperuser"`
- Open `https://<app>.fly.dev/<DJANGO_ADMIN_URL>` and add universities and domains.
- Check the health endpoint: `curl https://<app>.fly.dev/healthz`

## Before real users

- **Email domain.** Send from your own domain with SPF, DKIM and DMARC set up in
  Brevo, or university mail servers will spam-folder the codes.
- **Backups.** Turn on daily database backups at your Postgres provider, and
  snapshot the media volume (`fly volumes snapshots`).
- **Privacy policy** naming Brevo (email) and your hosting providers.
- **One machine** until media moves to object storage (a volume belongs to one
  machine). That's plenty for the first thousands of users.
