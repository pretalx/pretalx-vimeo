import pytest
from django.urls import reverse
from django_scopes import scope, scopes_disabled

from pretalx.agenda.signals import register_recording_provider
from pretalx.event.domain.plugins import disable_plugin

from pretalx_vimeo.models import VimeoLink
from pretalx_vimeo.recording import VimeoProvider
from pretalx_vimeo.signals import vimeo_settings

SETTINGS_URL_NAME = "plugins:pretalx_vimeo:settings"
API_LIST_URL_NAME = "plugins:pretalx_vimeo:api_list"
API_SINGLE_URL_NAME = "plugins:pretalx_vimeo:api_single"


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
@pytest.mark.parametrize("user_fixture", (None, "outsider_user"))
@pytest.mark.parametrize("url_name", (API_LIST_URL_NAME, API_SINGLE_URL_NAME))
def test_api_rejects_unauthorised_users(
    client, event, submission, vimeo_link, request, user_fixture, url_name
):
    if user_fixture:
        client.force_login(request.getfixturevalue(user_fixture))
    kwargs = {"event": event.slug}
    if url_name == API_SINGLE_URL_NAME:
        kwargs["code"] = submission.code
    response = client.get(reverse(url_name, kwargs=kwargs))
    assert response.status_code == 404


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
def test_api_list(orga_client, event, vimeo_link):
    url = reverse(API_LIST_URL_NAME, kwargs={"event": event.slug})
    response = orga_client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert len(data["results"]) == 1
    assert data["results"][0]["submission"] == vimeo_link.submission.code


@pytest.mark.django_db
def test_api_list_reviewer_without_speaker_names(review_client, event, vimeo_link):
    with scopes_disabled():
        event.organiser.teams.filter(is_reviewer=True).update(
            force_hide_speaker_names=True
        )
    url = reverse(API_LIST_URL_NAME, kwargs={"event": event.slug})
    response = review_client.get(url)
    assert response.status_code == 200
    assert len(response.json()["results"]) == 1


@pytest.mark.django_db
def test_api_list_empty(orga_client, event):
    url = reverse(API_LIST_URL_NAME, kwargs={"event": event.slug})
    response = orga_client.get(url)
    assert response.status_code == 200
    assert response.json()["results"] == []


@pytest.mark.django_db
def test_api_single(orga_client, event, submission, vimeo_link):
    url = reverse(
        API_SINGLE_URL_NAME, kwargs={"event": event.slug, "code": submission.code}
    )
    response = orga_client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert data["submission"] == submission.code
    assert "vimeo.com" in data["vimeo_link"]


@pytest.mark.django_db
def test_api_single_no_link(orga_client, event, submission):
    url = reverse(
        API_SINGLE_URL_NAME, kwargs={"event": event.slug, "code": submission.code}
    )
    response = orga_client.get(url)
    assert response.status_code == 200
    assert response.json() == {}


@pytest.mark.django_db
def test_api_single_not_found(orga_client, event):
    url = reverse(API_SINGLE_URL_NAME, kwargs={"event": event.slug, "code": "ZZZZZZ"})
    response = orga_client.get(url)
    assert response.status_code == 404


@pytest.mark.django_db
def test_vimeo_link_properties(vimeo_link):
    assert vimeo_link.player_link == "https://player.vimeo.com/video/123456789"
    assert vimeo_link.vimeo_link == "https://vimeo.com/video/123456789"
    assert "iframe" in vimeo_link.iframe
    assert "player.vimeo.com" in vimeo_link.iframe
    serialized = vimeo_link.serialize()
    assert serialized["submission"] == vimeo_link.submission.code
    assert serialized["vimeo_link"] == vimeo_link.vimeo_link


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


@pytest.mark.django_db
def test_api_404_when_plugin_disabled(orga_client, event, vimeo_link):
    # The event middleware blocks disabled (visible) plugins, so API requests
    # 404 before the view runs.
    with scopes_disabled():
        disable_plugin(event, "pretalx_vimeo")
        event.save()
    url = reverse(API_LIST_URL_NAME, kwargs={"event": event.slug})
    response = orga_client.get(url)
    assert response.status_code == 404
