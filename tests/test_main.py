from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from django_scopes import scope, scopes_disabled
from rest_framework.test import APIClient

from pretalx.agenda.signals import register_recording_provider
from pretalx.event.domain.plugins import disable_plugin

from pretalx_vimeo.models import VimeoLink
from pretalx_vimeo.recording import VimeoProvider
from pretalx_vimeo.signals import vimeo_settings

SETTINGS_URL_NAME = "plugins:pretalx_vimeo:settings"


@pytest.mark.django_db
def test_orga_can_access_settings(orga_client, event):
    response = orga_client.get(
        reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug}), follow=True
    )
    assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("user_fixture", "expected"),
    ((None, 302), ("outsider_user", 404), ("review_user", 404)),
)
def test_settings_rejects_unauthorised_users(
    client, event, submission, schedule, request, user_fixture, expected
):
    if user_fixture:
        client.force_login(request.getfixturevalue(user_fixture))
    url = reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug})
    get_response = client.get(url)
    post_response = client.post(
        url, {f"video_id_{submission.code}": "https://vimeo.com/123456789"}
    )
    assert get_response.status_code == expected
    assert post_response.status_code == expected
    if expected == 302:
        assert "/login/" in get_response.url
    with scopes_disabled():
        assert not VimeoLink.objects.filter(submission=submission).exists()


@pytest.mark.django_db
def test_settings_nav_entry_active_on_settings_page(orga_client, event):
    response = orga_client.get(reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug}))
    request = response.wsgi_request
    [entry] = vimeo_settings(sender=event, request=request)
    assert entry["active"] is True


@pytest.mark.django_db
def test_settings_without_schedule_shows_info(orga_client, event):
    response = orga_client.get(
        reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug}), follow=True
    )
    assert response.status_code == 200
    assert b"schedule" in response.content.lower()


@pytest.mark.django_db
def test_post_without_schedule_shows_error(orga_client, event):
    response = orga_client.post(
        reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug}), data={}, follow=True
    )
    assert response.status_code == 200


@pytest.mark.django_db
def test_orga_can_save_vimeo_url(orga_client, event, submission, schedule):
    url = reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug})
    response = orga_client.post(
        url, {f"video_id_{submission.code}": "https://vimeo.com/123456789"}, follow=True
    )
    assert response.status_code == 200
    with scopes_disabled():
        link = VimeoLink.objects.get(submission=submission)
        assert link.video_id == "123456789"
        log = submission.logged_actions().get(action_type="pretalx_vimeo.link.changed")
        assert log.display

    orga_client.post(
        url, {f"video_id_{submission.code}": "https://vimeo.com/123456789"}
    )
    with scopes_disabled():
        assert (
            submission.logged_actions()
            .filter(action_type__startswith="pretalx_vimeo.")
            .count()
            == 1
        )


@pytest.mark.parametrize(
    ("value", "video_id", "video_hash"),
    (
        ("https://vimeo.com/video/1231699412", "1231699412", ""),
        (
            "https://vimeo.com/1230837194/e1c69878b7?fl=pl&fe=sh",
            "1230837194",
            "e1c69878b7",
        ),
        (
            "https://player.vimeo.com/video/1230837194?h=e1c69878b7",
            "1230837194",
            "e1c69878b7",
        ),
        ("https://vimeo.com/showcase/111/video/222", "222", ""),
        ("https://vimeo.com/channels/staffpicks/333", "333", ""),
        ("https://vimeo.com/444/not-a-hash", "444", ""),
    ),
)
@pytest.mark.django_db
def test_orga_can_save_vimeo_url_variants(
    orga_client, event, submission, schedule, value, video_id, video_hash
):
    url = reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug})
    response = orga_client.post(
        url, {f"video_id_{submission.code}": value}, follow=True
    )
    assert response.status_code == 200
    with scopes_disabled():
        link = VimeoLink.objects.get(submission=submission)
        assert link.video_id == video_id
        assert link.video_hash == video_hash


@pytest.mark.parametrize(
    "value",
    (
        "https://youtube.com/watch?v=abc",
        "https://example.com/vimeo.com/123",
        "https://vimeo.com/channels/staffpicks",
    ),
)
@pytest.mark.django_db
def test_orga_invalid_url_variants_rejected(
    orga_client, event, submission, schedule, value
):
    url = reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug})
    response = orga_client.post(url, {f"video_id_{submission.code}": value})
    assert response.status_code == 200
    with scopes_disabled():
        assert not VimeoLink.objects.filter(submission=submission).exists()


@pytest.mark.django_db
def test_orga_invalid_url_rejected(orga_client, event, submission, schedule):
    url = reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug})
    response = orga_client.post(
        url,
        {f"video_id_{submission.code}": "https://youtube.com/watch?v=abc"},
        follow=True,
    )
    assert response.status_code == 200
    with scopes_disabled():
        assert not VimeoLink.objects.filter(submission=submission).exists()


@pytest.mark.django_db
def test_orga_can_clear_vimeo_url(orga_client, event, submission, schedule, vimeo_link):
    url = reverse(SETTINGS_URL_NAME, kwargs={"event": event.slug})
    response = orga_client.post(url, {f"video_id_{submission.code}": ""}, follow=True)
    assert response.status_code == 200
    with scopes_disabled():
        assert not VimeoLink.objects.filter(submission=submission).exists()
        log = submission.logged_actions().get(action_type="pretalx_vimeo.link.deleted")
        assert log.display

    orga_client.post(url, {f"video_id_{submission.code}": ""})
    with scopes_disabled():
        assert (
            submission.logged_actions()
            .filter(action_type__startswith="pretalx_vimeo.")
            .count()
            == 1
        )


@pytest.mark.django_db
def test_vimeo_link_properties(vimeo_link):
    assert vimeo_link.player_link == "https://player.vimeo.com/video/123456789"
    assert vimeo_link.vimeo_link == "https://vimeo.com/video/123456789"
    assert "iframe" in vimeo_link.iframe
    assert "player.vimeo.com" in vimeo_link.iframe


@pytest.mark.django_db
def test_vimeo_link_properties_unlisted(submission):
    with scopes_disabled():
        link = VimeoLink.objects.create(
            submission=submission, video_id="1230837194", video_hash="e1c69878b7"
        )
    assert link.player_link == "https://player.vimeo.com/video/1230837194?h=e1c69878b7"
    assert link.vimeo_link == "https://vimeo.com/1230837194/e1c69878b7"


@pytest.mark.django_db
def test_vimeo_link_iframe_escapes_video_id(submission):
    # The iframe is rendered with |safe on the public talk page, so the
    # video_id must be HTML-escaped at build time.
    with scopes_disabled():
        link = VimeoLink.objects.create(submission=submission, video_id='"><b>x')
    iframe = link.iframe
    assert "<b>" not in iframe
    assert "&quot;&gt;&lt;b&gt;" in iframe


@pytest.mark.django_db
def test_recording_provider_with_link(event, submission, vimeo_link):
    provider = VimeoProvider(event)
    with scope(event=event):
        recording = provider.get_recording(submission)
    assert recording is not None
    assert "iframe" in recording
    assert recording["csp_header"] == "https://player.vimeo.com"


@pytest.mark.django_db
def test_recording_provider_without_link(event, submission):
    provider = VimeoProvider(event)
    with scope(event=event):
        recording = provider.get_recording(submission)
    assert recording is None


@pytest.mark.django_db
def test_signal_registers_recording_provider(event):
    responses = register_recording_provider.send(event)
    providers = [response for _, response in responses]
    assert any(isinstance(provider, VimeoProvider) for provider in providers)


def _plugin_log_count(submission):
    with scopes_disabled():
        return (
            submission.logged_actions()
            .filter(action_type__startswith="pretalx_vimeo.")
            .count()
        )


@pytest.mark.django_db
def test_api_list_and_detail(api_client, event, vimeo_link):
    expected = {
        "submission": vimeo_link.submission.code,
        "vimeo_link": "https://vimeo.com/video/123456789",
    }
    response = api_client.get(f"/api/events/{event.slug}/p/vimeo/")
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["results"] == [expected]

    response = api_client.get(
        f"/api/events/{event.slug}/p/vimeo/{vimeo_link.submission.code}/"
    )
    assert response.status_code == 200
    assert response.json() == expected


@pytest.mark.django_db
def test_api_legacy_detail_url_redirects(api_client, event, vimeo_link):
    code = vimeo_link.submission.code
    response = api_client.get(f"/api/events/{event.slug}/submissions/{code}/p/vimeo/")
    assert response.status_code == 301
    assert response.url == f"/api/events/{event.slug}/p/vimeo/{code}/"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("user_fixture", "public_schedule", "expected"),
    (
        (None, True, 200),
        (None, False, 401),
        ("outsider_user", False, 403),
        ("review_user", False, 200),
        ("hidden_names_reviewer", False, 403),
    ),
)
def test_api_read_permissions(
    event, vimeo_link, request, user_fixture, public_schedule, expected
):
    if public_schedule:
        request.getfixturevalue("schedule")
    client = APIClient()
    if user_fixture == "hidden_names_reviewer":
        with scopes_disabled():
            event.organiser.teams.filter(is_reviewer=True).update(
                force_hide_speaker_names=True
            )
        user_fixture = "review_user"
    if user_fixture:
        client.force_authenticate(user=request.getfixturevalue(user_fixture))
    code = vimeo_link.submission.code
    for path in ("", f"{code}/"):
        response = client.get(f"/api/events/{event.slug}/p/vimeo/{path}")
        assert response.status_code == expected


@pytest.mark.django_db
def test_api_404_when_plugin_disabled(api_client, event, vimeo_link):
    with scopes_disabled():
        disable_plugin(event, "pretalx_vimeo")
        event.save()
    response = api_client.get(f"/api/events/{event.slug}/p/vimeo/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_api_create(api_client, orga_user, event, submission):
    response = api_client.post(
        f"/api/events/{event.slug}/p/vimeo/",
        data={
            "submission": submission.code,
            "vimeo_link": "https://vimeo.com/1230837194/e1c69878b7",
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.json() == {
        "submission": submission.code,
        "vimeo_link": "https://vimeo.com/1230837194/e1c69878b7",
    }
    with scopes_disabled():
        link = VimeoLink.objects.get(submission=submission)
        log = submission.logged_actions().get(action_type="pretalx_vimeo.link.changed")
    assert (link.video_id, link.video_hash) == ("1230837194", "e1c69878b7")
    assert log.person == orga_user


@pytest.mark.django_db
def test_api_create_existing_replaces(api_client, event, vimeo_link):
    code = vimeo_link.submission.code
    response = api_client.post(
        f"/api/events/{event.slug}/p/vimeo/",
        data={"submission": code, "vimeo_link": "https://vimeo.com/555"},
        format="json",
    )
    assert response.status_code == 201
    with scopes_disabled():
        assert VimeoLink.objects.get(submission__code=code).video_id == "555"
        assert VimeoLink.objects.filter(submission__code=code).count() == 1


@pytest.mark.django_db
def test_api_create_rejects_invalid_url(api_client, event, submission):
    response = api_client.post(
        f"/api/events/{event.slug}/p/vimeo/",
        data={
            "submission": submission.code,
            "vimeo_link": "https://youtube.com/watch?v=abc",
        },
        format="json",
    )
    assert response.status_code == 400
    assert "vimeo_link" in response.json()
    with scopes_disabled():
        assert not VimeoLink.objects.filter(submission=submission).exists()


@pytest.mark.django_db
def test_api_update(api_client, event, vimeo_link):
    url = f"/api/events/{event.slug}/p/vimeo/{vimeo_link.submission.code}/"
    data = {"vimeo_link": "https://player.vimeo.com/video/42?h=abc"}
    response = api_client.patch(url, data=data, format="json")
    assert response.status_code == 200
    api_client.patch(url, data=data, format="json")
    vimeo_link.refresh_from_db()
    assert (vimeo_link.video_id, vimeo_link.video_hash) == ("42", "abc")
    assert _plugin_log_count(vimeo_link.submission) == 1


@pytest.mark.django_db
def test_api_update_cannot_move_link(api_client, event, vimeo_link):
    with scopes_disabled():
        other = event.submissions.create(
            title="Other Talk",
            submission_type=event.cfp.default_type,
            content_locale="en",
        )
    response = api_client.put(
        f"/api/events/{event.slug}/p/vimeo/{vimeo_link.submission.code}/",
        data={"submission": other.code, "vimeo_link": "https://vimeo.com/1"},
        format="json",
    )
    assert response.status_code == 400
    vimeo_link.refresh_from_db()
    assert vimeo_link.video_id == "123456789"


@pytest.mark.django_db
def test_api_delete(api_client, orga_user, event, vimeo_link):
    submission = vimeo_link.submission
    response = api_client.delete(f"/api/events/{event.slug}/p/vimeo/{submission.code}/")
    assert response.status_code == 204
    with scopes_disabled():
        assert not VimeoLink.objects.filter(submission=submission).exists()
        log = submission.logged_actions().get(action_type="pretalx_vimeo.link.deleted")
    assert log.person == orga_user
    assert log.display


@pytest.mark.django_db
def test_api_bulk_import_json(api_client, event, submission):
    response = api_client.post(
        f"/api/events/{event.slug}/p/vimeo/import/",
        data=[{"submission": submission.code, "vimeo_link": "https://vimeo.com/77"}],
        format="json",
    )
    assert response.status_code == 201
    with scopes_disabled():
        assert VimeoLink.objects.get(submission=submission).video_id == "77"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("parsed", "expected"),
    (
        (None, 400),
        ({"a": "1", "b": "2"}, 400),
        ({"file": "submission,vimeo_link\n{code},https://vimeo.com/88\n"}, 201),
    ),
)
def test_api_bulk_import_file(api_client, event, submission, parsed, expected):
    if parsed:
        parsed = {
            key: value.format(code=submission.code) for key, value in parsed.items()
        }
    with patch("pretalx_vimeo.api.parsers.FileUploadParser") as parser_cls:
        parser_cls.return_value = MagicMock(parse=MagicMock(return_value=parsed))
        response = api_client.post(
            f"/api/events/{event.slug}/p/vimeo/import/",
            data=b"x",
            content_type="text/csv",
        )
    assert response.status_code == expected
    with scopes_disabled():
        assert VimeoLink.objects.filter(submission=submission).exists() == (
            expected == 201
        )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("user_fixture", "expected"),
    ((None, 401), ("outsider_user", 403), ("review_user", 403)),
)
@pytest.mark.parametrize(
    ("method", "path", "data"),
    (
        ("post", "", {"vimeo_link": "https://vimeo.com/999"}),
        ("patch", "{code}/", {"vimeo_link": "https://vimeo.com/999"}),
        ("delete", "{code}/", None),
        ("post", "import/", [{"vimeo_link": "https://vimeo.com/999"}]),
    ),
)
def test_api_write_rejects_unauthorised_users(
    event, vimeo_link, request, user_fixture, expected, method, path, data
):
    client = APIClient()
    if user_fixture:
        client.force_authenticate(user=request.getfixturevalue(user_fixture))
    code = vimeo_link.submission.code
    if isinstance(data, dict):
        data = {**data, "submission": code}
    elif data:
        data = [{**row, "submission": code} for row in data]
    response = getattr(client, method)(
        f"/api/events/{event.slug}/p/vimeo/{path.format(code=code)}",
        data=data,
        format="json",
    )
    assert response.status_code == expected
    with scopes_disabled():
        assert VimeoLink.objects.get(submission__code=code).video_id == "123456789"
