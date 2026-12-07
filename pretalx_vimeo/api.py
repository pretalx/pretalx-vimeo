import csv

from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import RedirectView
from rest_framework import parsers, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from pretalx.api.permissions import ApiPermission, PluginPermission
from pretalx.submission.models import Submission

from .forms import parse_vimeo_url
from .models import VimeoLink


class EventSubmissionField(serializers.SlugRelatedField):
    def __init__(self, **kwargs):
        super().__init__(
            slug_field="code", queryset=Submission.objects.none(), **kwargs
        )

    def get_queryset(self):
        instance = self.parent.instance
        if instance:
            return Submission.objects.filter(pk=instance.submission_id)
        return self.context["request"].event.submissions.all()


class VimeoURLField(serializers.Field):
    def __init__(self, **kwargs):
        super().__init__(source="*", **kwargs)

    def to_representation(self, value):
        return value.vimeo_link

    def to_internal_value(self, data):
        parsed = parse_vimeo_url(data) if isinstance(data, str) else None
        if not parsed:
            raise serializers.ValidationError(_("Please provide a Vimeo URL!"))
        return {"video_id": parsed[0], "video_hash": parsed[1]}


class VimeoLinkSerializer(serializers.ModelSerializer):
    submission = serializers.SlugRelatedField(slug_field="code", read_only=True)
    vimeo_link = VimeoURLField(read_only=True)

    class Meta:
        model = VimeoLink
        fields = ["submission", "vimeo_link"]


class VimeoLinkWriteSerializer(VimeoLinkSerializer):
    submission = EventSubmissionField()
    vimeo_link = VimeoURLField()

    def save(self, **kwargs):
        if not self.instance:
            self.instance = VimeoLink.objects.filter(
                submission=self.validated_data["submission"]
            ).first()
        old = (
            (self.instance.video_id, self.instance.video_hash)
            if self.instance
            else None
        )
        instance = super().save(**kwargs)
        if (instance.video_id, instance.video_hash) != old:
            instance.submission.log_action(
                "pretalx_vimeo.link.changed",
                person=self.context["request"].user,
                orga=True,
            )
        return instance


class VimeoLinkViewSet(viewsets.ModelViewSet):
    serializer_class = VimeoLinkSerializer
    queryset = VimeoLink.objects.none()
    permission_classes = [ApiPermission & PluginPermission]
    plugin_required = "pretalx_vimeo"
    lookup_field = "submission__code"
    permission_map = {"bulk_import": "event.update_event"}

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return VimeoLinkWriteSerializer
        return VimeoLinkSerializer

    def get_queryset(self):
        return (
            VimeoLink.objects.filter(
                submission__event=getattr(self.request, "event", None)
            )
            .select_related("submission")
            .order_by("submission__code")
        )

    def perform_destroy(self, instance):
        instance.submission.log_action(
            "pretalx_vimeo.link.deleted", person=self.request.user, orga=True
        )
        instance.delete()

    @action(detail=False, methods=["post"], url_path="import", url_name="import")
    def bulk_import(self, request, *args, **kwargs):
        data = None
        if request.content_type == "application/json":
            data = request.data
        if not data:
            parser = parsers.FileUploadParser()
            data = parser.parse(request, parser_context={"request": request})
        if not data:
            return Response(status=status.HTTP_400_BAD_REQUEST)

        if not isinstance(data, list):
            if len(data) > 1:
                return Response(status=status.HTTP_400_BAD_REQUEST)
            try:
                data = [
                    line
                    for line in csv.DictReader(next(iter(data.values())).splitlines())
                    if any(line.values())
                ]
            except Exception:  # noqa: BLE001
                return Response(status=status.HTTP_400_BAD_REQUEST)

        for row in data:
            serializer = VimeoLinkWriteSerializer(
                data=row, context={"request": request}
            )
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(status=status.HTTP_201_CREATED)


class LegacyDetailRedirect(RedirectView):
    permanent = True

    def get_redirect_url(self, event, code):
        return reverse(
            "plugins:pretalx_vimeo:vimeo-detail",
            kwargs={"event": event, "submission__code": code},
        )
