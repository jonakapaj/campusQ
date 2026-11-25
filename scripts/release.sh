#!/usr/bin/env sh
# Runs once per deploy, before new machines start (fly.toml release_command).
set -eu
python manage.py migrate --noinput
python manage.py createcachetable
python manage.py check --deploy --fail-level WARNING
