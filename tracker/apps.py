from django.apps import AppConfig
from django.core import checks
from django.core.exceptions import ImproperlyConfigured


class TrackerConfig(AppConfig):
    name = "tracker"

    def ready(self):
        checks.register(check_job_provider)


def check_job_provider(app_configs, **kwargs):
    # Runs when the server (or any manage.py command) starts, so a typo in JOB_PROVIDER
    # or a missing key shows up right away instead of on the first search.
    from .providers import get_job_source

    try:
        get_job_source()
    except ImproperlyConfigured as problem:
        return [checks.Error(str(problem), id="tracker.E001")]
    return []
