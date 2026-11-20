# The notes log on each application: entries are added, never changed, newest first.

import io

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from tracker.domain.errors import InvalidNote
from tracker.models import ApplicationNote, Via
from tracker.services import ApplicationService


def cli(user, *args):
    out = io.StringIO()
    call_command("cooptrack", "--user", user.email, *args, stdout=out)
    return out.getvalue()


@pytest.fixture
def signed_in(client, user):
    client.force_login(user)
    return client


def test_notes_keep_a_history_newest_first(user, make_application):
    app = make_application(user)
    service = ApplicationService(user)
    service.add_note(app, "Phone screen booked", "recruiter")
    service.add_note(app, "  Went well, asked about Django  ", "interview")

    notes = service.notes(app)
    assert [n.text for n in notes] == ["Went well, asked about Django", "Phone screen booked"]
    assert [n.kind for n in notes] == ["interview", "recruiter"]


def test_empty_or_unknown_notes_are_refused(user, make_application):
    app = make_application(user)
    service = ApplicationService(user)
    with pytest.raises(InvalidNote):
        service.add_note(app, "   ")
    with pytest.raises(InvalidNote, match="Unknown note type"):
        service.add_note(app, "hello", "gossip")
    assert not ApplicationNote.objects.exists()


def test_the_website_and_the_cli_add_to_the_same_log(signed_in, user, make_application):
    app = make_application(user, company="Shopify")
    signed_in.post(reverse("tracker:add_note", args=[app.pk]), {"text": "From the site", "kind": "general"})
    assert "(recruiter)" in cli(user, "note", str(app.pk), "From the terminal", "--kind", "recruiter")

    assert [(n.text, n.via) for n in app.note_entries.all()] == [
        ("From the terminal", Via.CLI),
        ("From the site", Via.WEB),
    ]
    log = cli(user, "notes", str(app.pk))
    assert "From the site" in log and "via Command line" in log
    page = signed_in.get(reverse("tracker:detail", args=[app.pk])).content.decode()
    assert "From the terminal" in page and "Recruiter" in page


def test_notes_belong_to_one_user(signed_in, user, other_user, make_application):
    theirs = make_application(other_user)
    assert signed_in.post(reverse("tracker:add_note", args=[theirs.pk]), {"text": "mine now"}).status_code == 404
    with pytest.raises(CommandError, match="no application"):
        cli(user, "note", str(theirs.pk), "mine now")
    assert not ApplicationNote.objects.exists()
