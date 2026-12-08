# Saved searches: check a search again later and see only what's new.

import io

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from tracker.domain.errors import InvalidSearch, NotFound
from tracker.models import SavedSearch, SeenPosting
from tracker.services import ApplicationService


def cli(user, *args):
    out = io.StringIO()
    call_command("cooptrack", "--user", user.email, *args, stdout=out)
    return out.getvalue()


@pytest.fixture
def signed_in(client, user):
    client.force_login(user)
    return client


def ids(result):
    return [p.id for p in result.new_postings]


def test_the_first_check_shows_everything_and_the_second_shows_nothing(user):
    service = ApplicationService(user)
    search, created = service.watch_search("developer", "Ontario")
    assert created

    first = service.check_search(search)
    assert len(first.new_postings) == first.total == 6
    assert first.previous_check is None

    second = service.check_search(search)
    assert second.new_postings == [] and second.total == 6
    assert second.previous_check is not None


def test_a_new_provider_only_adds_the_postings_that_are_really_new(user, settings):
    service = ApplicationService(user)
    search, _ = service.watch_search("developer")
    settings.JOB_PROVIDER = "sample"
    service.check_search(search)

    settings.JOB_PROVIDER = "sample,campus"
    later = service.check_search(search)
    # c-1 and c-2 are the same jobs as s-1 and s-3, so only the other three are new.
    assert sorted(ids(later)) == ["c-3", "c-4", "c-5"]
    assert SeenPosting.objects.filter(search=search).count() == 9


def test_new_postings_keep_the_saved_sort_order(user):
    service = ApplicationService(user)
    search, _ = service.watch_search("developer", ranking="pay")
    result = service.check_search(search)
    assert ids(result)[:2] == ["s-5", "s-2"]  # best paid first


def test_saving_the_same_search_twice_keeps_one(user):
    service = ApplicationService(user)
    first, _ = service.watch_search("  developer ", "Hamilton")
    again, created = service.watch_search("developer", "Hamilton")
    assert first == again and not created
    assert SavedSearch.objects.count() == 1


def test_bad_searches_are_refused(user):
    service = ApplicationService(user)
    with pytest.raises(InvalidSearch):
        service.watch_search("   ")
    with pytest.raises(InvalidSearch, match="sort order"):
        service.watch_search("developer", ranking="nope")


def test_saved_searches_belong_to_one_user(user, other_user):
    theirs, _ = ApplicationService(other_user).watch_search("developer")
    mine = ApplicationService(user)
    assert mine.saved_searches() == []
    with pytest.raises(NotFound):
        mine.check_search(theirs)
    with pytest.raises(NotFound):
        mine.unwatch(theirs.pk)


def test_the_website_flow(signed_in, user):
    signed_in.get(reverse("tracker:jobs"), {"q": "developer", "rank": "newest"})
    response = signed_in.post(reverse("tracker:watch"), {"q": "developer", "where": "", "rank": "newest"})
    assert response.status_code == 302
    search = SavedSearch.objects.for_user(user).get()

    page = signed_in.get(reverse("tracker:searches")).content.decode()
    assert "developer" in page and "not checked yet" in page

    checked = signed_in.post(reverse("tracker:check_search", args=[search.pk])).content.decode()
    assert "6 new of 6" in checked and "Software Developer Co-op" in checked and "Save to board" in checked
    again = signed_in.post(reverse("tracker:check_search", args=[search.pk])).content.decode()
    assert "Nothing new" in again

    signed_in.post(reverse("tracker:unwatch", args=[search.pk]))
    assert not SavedSearch.objects.exists()


def test_other_peoples_searches_are_404_on_the_website(signed_in, other_user):
    theirs, _ = ApplicationService(other_user).watch_search("developer")
    assert signed_in.post(reverse("tracker:check_search", args=[theirs.pk])).status_code == 404
    assert signed_in.post(reverse("tracker:unwatch", args=[theirs.pk])).status_code == 404


def test_the_cli_and_the_website_share_saved_searches(signed_in, user):
    assert "Saved search #" in cli(user, "watch", "developer", "--where", "Ontario")
    search = SavedSearch.objects.for_user(user).get()
    assert "developer" in cli(user, "watching") and "never" in cli(user, "watching")

    assert "6 new of 6" in cli(user, "check", str(search.pk))
    # The website sees what the command line already showed.
    page = signed_in.post(reverse("tracker:check_search", args=[search.pk])).content.decode()
    assert "Nothing new" in page

    assert "removed" in cli(user, "unwatch", str(search.pk))
    with pytest.raises(CommandError, match="no saved search"):
        cli(user, "check", str(search.pk))
