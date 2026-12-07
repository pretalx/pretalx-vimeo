import datetime as dt

import pytest
from django.core import management
from django_scopes import scopes_disabled
from rest_framework.test import APIClient

from pretalx.event.domain.event import initialise_event
from pretalx.event.domain.plugins import enable_plugin
from pretalx.event.models import Event, Organiser, Team
from pretalx.person.enums import EmailVerificationState
from pretalx.person.models import User
from pretalx.schedule.domain.release import freeze_schedule
from pretalx.schedule.models import Room, TalkSlot
from pretalx.submission.models import Submission, SubmissionType

from pretalx_vimeo.models import VimeoLink


@pytest.fixture(scope="session", autouse=True)
def collect_static(request):
    management.call_command("collectstatic", "--noinput", "--clear")


@pytest.fixture
def organiser():
    with scopes_disabled():
        o = Organiser.objects.create(name="Super Organiser", slug="superorganiser")
        Team.objects.create(
            name="Organisers",
            organiser=o,
            can_create_events=True,
            can_change_teams=True,
            can_change_organiser_settings=True,
            can_change_event_settings=True,
            can_change_submissions=True,
        )
        Team.objects.create(name="Reviewers", organiser=o, is_reviewer=True)
    return o


@pytest.fixture
def event(organiser):
    today = dt.date.today()
    with scopes_disabled():
        event = Event.objects.create(
            name="Fancy testevent",
            is_public=True,
            slug="test",
            email="orga@orga.org",
            date_from=today,
            date_to=today + dt.timedelta(days=3),
            organiser=organiser,
        )
        initialise_event(event)
        enable_plugin(event, "pretalx_vimeo")
        event.save()
        for team in organiser.teams.all():
            team.limit_events.add(event)
    return event


@pytest.fixture
def orga_user(event):
    with scopes_disabled():
        user = User.objects.create_user(
            password="orgapassw0rd",
            email="orgauser@orga.org",
            name="Orga User",
            email_verification_state=EmailVerificationState.VERIFIED,
        )
        team = event.organiser.teams.filter(
            can_change_organiser_settings=True, is_reviewer=False
        ).first()
        team.members.add(user)
        team.save()
    return user


@pytest.fixture
def review_user(event):
    with scopes_disabled():
        user = User.objects.create_user(
            password="reviewpassw0rd",
            email="reviewuser@orga.org",
            name="Review User",
            email_verification_state=EmailVerificationState.VERIFIED,
        )
        team = event.organiser.teams.filter(
            can_change_organiser_settings=False, is_reviewer=True
        ).first()
        team.members.add(user)
        team.save()
    return user


@pytest.fixture
def outsider_user():
    with scopes_disabled():
        return User.objects.create_user(
            password="outsiderpassw0rd",
            email="outsider@example.org",
            name="Outsider",
            email_verification_state=EmailVerificationState.VERIFIED,
        )


@pytest.fixture
def orga_client(orga_user, client):
    client.force_login(orga_user)
    return client


@pytest.fixture
def api_client(orga_user):
    client = APIClient()
    client.force_authenticate(user=orga_user)
    return client


@pytest.fixture
def room(event):
    with scopes_disabled():
        return Room.objects.create(event=event, name="Main Room", position=0)


@pytest.fixture
def submission(event):
    with scopes_disabled():
        sub_type = SubmissionType.objects.filter(event=event).first()
        if not sub_type:
            sub_type = SubmissionType.objects.create(
                event=event, name="Talk", default_duration=60
            )
        sub = Submission.objects.create(
            title="Test Talk",
            event=event,
            submission_type=sub_type,
            content_locale="en",
        )
        sub.accept()
        sub.confirm()
        return sub


@pytest.fixture
def schedule(event, submission, room):
    with scopes_disabled():
        TalkSlot.objects.create(
            submission=submission,
            schedule=event.wip_schedule,
            room=room,
            start=event.datetime_from,
            end=event.datetime_from + dt.timedelta(minutes=60),
            is_visible=True,
        )
        freeze_schedule(event.wip_schedule, name="v1")
        return event.current_schedule


@pytest.fixture
def vimeo_link(submission):
    with scopes_disabled():
        return VimeoLink.objects.create(submission=submission, video_id="123456789")
