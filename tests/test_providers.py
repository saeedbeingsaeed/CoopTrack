# Switching job providers: the same service code works with every provider, the choice
# comes from config only, and nothing outside tracker/providers mentions a provider.

import io
import pathlib
import threading

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError

from tracker.apps import check_job_provider
from tracker.domain.errors import JobSearchError
from tracker.domain.postings import JobSource, Posting
from tracker.providers import get_job_source
from tracker.providers.aggregate import AggregateJobSource
from tracker.services import ApplicationService

ROOT = pathlib.Path(__file__).resolve().parent.parent


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def adzuna_settings(settings, monkeypatch):
    from django.core.cache import cache

    from tracker.providers import adzuna

    cache.clear()
    settings.ADZUNA_APP_ID, settings.ADZUNA_APP_KEY = "id", "key"
    body = b'{"results": [{"id": 1, "title": "Developer Co-op", "company": {"display_name": "Acme"}}]}'
    monkeypatch.setattr(adzuna.urllib.request, "urlopen", lambda url, timeout: FakeResponse(body))


@pytest.mark.parametrize("provider", ["sample", "campus", "adzuna", "sample,campus", "adzuna,campus"])
def test_every_provider_answers_the_same_search_the_same_way(user, settings, adzuna_settings, provider):
    settings.JOB_PROVIDER = provider
    results = ApplicationService(user).search_jobs("developer co-op", ranking="newest")

    assert results.postings and all(isinstance(p, Posting) for p in results.postings)
    assert len({p.id for p in results.postings}) == len(results.postings)
    assert results.source_name


@pytest.mark.parametrize(
    "provider, name",
    [
        ("sample", "local sample data"),
        ("campus", "campus board"),
        ("adzuna", "Adzuna"),
        ("sample,campus", "local sample data + campus board"),
    ],
)
def test_the_setting_alone_picks_the_provider(settings, adzuna_settings, provider, name):
    settings.JOB_PROVIDER = provider
    assert get_job_source().name == name


def test_a_provider_can_be_picked_for_one_run_without_changing_the_setting(user, settings):
    settings.JOB_PROVIDER = "sample"
    out = io.StringIO()
    call_command("cooptrack", "--user", user.email, "--provider", "campus", "search", "dev", stdout=out)
    assert "from campus board" in out.getvalue() and "[c-3]" in out.getvalue()
    with pytest.raises(CommandError, match="Unknown job provider"):
        call_command("cooptrack", "--user", user.email, "--provider", "nope", "search", "dev")


def test_a_bad_setting_is_reported_at_startup(settings):
    settings.JOB_PROVIDER = "typo"
    assert [e.id for e in check_job_provider(None)] == ["tracker.E001"]
    settings.JOB_PROVIDER = "adzuna"
    settings.ADZUNA_APP_ID = settings.ADZUNA_APP_KEY = ""
    with pytest.raises(ImproperlyConfigured, match="ADZUNA_APP_ID"):
        get_job_source()
    settings.JOB_PROVIDER = "sample"
    assert check_job_provider(None) == []


# Searching several boards at once


def test_the_same_job_on_two_boards_is_listed_once(settings):
    settings.JOB_PROVIDER = "sample,campus"
    ids = [p.id for p in get_job_source().search("x", "", 20)]
    assert len(ids) == 9  # 6 + 5 postings, 2 of them the same job
    assert "s-1" in ids and "c-1" not in ids  # the first board listed wins
    assert "s-3" in ids and "c-2" not in ids
    assert "c-3" in ids


def test_boards_are_searched_at_the_same_time():
    both_started = threading.Barrier(2, timeout=3)

    class Waits(JobSource):
        name = "waits"

        def search(self, keywords, location, limit):
            both_started.wait()  # only gets past this if the other search is running too
            return []

    assert AggregateJobSource([Waits(), Waits()]).search("x", "", 5) == []


def test_one_board_failing_is_skipped_but_all_failing_is_an_error():
    class Down(JobSource):
        name = "down"

        def search(self, keywords, location, limit):
            raise JobSearchError("down")

    class Up(JobSource):
        name = "up"

        def search(self, keywords, location, limit):
            return [Posting("u", "Dev", "Acme", "Toronto", None, None, None, "https://x")]

    assert [p.id for p in AggregateJobSource([Down(), Up()]).search("x", "", 5)] == ["u"]
    with pytest.raises(JobSearchError):
        AggregateJobSource([Down(), Down()]).search("x", "", 5)


# The core doesn't know any provider


def test_core_code_never_mentions_a_provider():
    core = [
        *ROOT.glob("tracker/domain/*.py"),
        *ROOT.glob("tracker/templates/**/*.html"),
        *ROOT.glob("templates/tracker/*.html"),
        *(ROOT / "tracker" / name for name in ("services.py", "views.py", "models.py", "urls.py", "scoping.py")),
        ROOT / "tracker/management/commands/cooptrack.py",
    ]
    assert len(core) > 10
    for path in core:
        text = path.read_text().lower()
        for word in ("adzuna", "campus", "samplejobsource", "api.adzuna"):
            assert word not in text, f"{path.relative_to(ROOT)} mentions {word}"
