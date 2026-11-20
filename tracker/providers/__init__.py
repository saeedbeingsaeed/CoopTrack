# Picks which job source the app uses. It's a setting (JOB_PROVIDER in .env) that is
# read when the server starts, so switching providers is a config change. Nothing
# outside this package mentions a provider by name.
#
# To add a provider: write a module here with a build() function that returns a
# JobSource, then add it to PROVIDERS.

import importlib

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .aggregate import AggregateJobSource

PROVIDERS = {
    "adzuna": "tracker.providers.adzuna",
    "sample": "tracker.providers.sample",
    "campus": "tracker.providers.campus",
}


def get_job_source(names=None):
    """names is one provider ("adzuna") or several separated by commas ("adzuna,campus")."""
    wanted = [name.strip().lower() for name in (names or settings.JOB_PROVIDER).split(",") if name.strip()]
    if not wanted:
        raise ImproperlyConfigured("JOB_PROVIDER is empty.")
    sources = [_build(name) for name in dict.fromkeys(wanted)]
    return sources[0] if len(sources) == 1 else AggregateJobSource(sources)


def _build(name):
    if name not in PROVIDERS:
        raise ImproperlyConfigured(f"Unknown job provider “{name}”. Use one of: {', '.join(PROVIDERS)}.")
    return importlib.import_module(PROVIDERS[name]).build()
