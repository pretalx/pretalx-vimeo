from django.urls import re_path
from rest_framework import routers

from pretalx.event.models.event import SLUG_REGEX

from .api import LegacyDetailRedirect, VimeoLinkViewSet
from .views import VimeoSettings

router = routers.SimpleRouter()
router.register(
    f"api/events/(?P<event>{SLUG_REGEX})/p/vimeo", VimeoLinkViewSet, basename="vimeo"
)

urlpatterns = [
    re_path(
        rf"^orga/event/(?P<event>{SLUG_REGEX})/settings/p/vimeo/$",
        VimeoSettings.as_view(),
        name="settings",
    ),
    re_path(
        rf"^api/events/(?P<event>{SLUG_REGEX})/submissions/(?P<code>[A-Z0-9]+)/p/vimeo/$",
        LegacyDetailRedirect.as_view(),
        name="api_single_legacy",
    ),
]
urlpatterns += router.urls
