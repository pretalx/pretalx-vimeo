from django.dispatch import receiver
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from pretalx.agenda.signals import register_recording_provider
from pretalx.common.signals import activitylog_display
from pretalx.orga.signals import nav_event_settings


@receiver(register_recording_provider, dispatch_uid="pretalx_vimeo_recording_provider")
def vimeo_provider(sender, **kwargs):
    from .recording import VimeoProvider  # noqa: PLC0415

    return VimeoProvider(sender)


@receiver(nav_event_settings, dispatch_uid="pretalx_vimeo_nav_settings")
def vimeo_settings(sender, request, **kwargs):
    if not request.user.has_perm("event.update_event", request.event):
        return []
    return [
        {
            "label": "Vimeo",
            "url": reverse(
                "plugins:pretalx_vimeo:settings", kwargs={"event": request.event.slug}
            ),
            "active": request.resolver_match.view_name
            == "plugins:pretalx_vimeo:settings",
        }
    ]


@receiver(activitylog_display, dispatch_uid="pretalx_vimeo_activitylog_display")
def vimeo_activitylog_display(sender, activitylog, **kwargs):
    return {
        "pretalx_vimeo.link.changed": _("The Vimeo link has been modified."),
        "pretalx_vimeo.link.deleted": _("The Vimeo link has been removed."),
    }.get(activitylog.action_type)
