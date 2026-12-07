from django.contrib import messages
from django.utils.translation import gettext_lazy as _
from django.views.generic import FormView

from pretalx.common.views.mixins import PermissionRequired

from .forms import VimeoUrlForm


class VimeoSettings(PermissionRequired, FormView):
    permission_required = "event.update_event"
    template_name = "pretalx_vimeo/settings.html"
    form_class = VimeoUrlForm

    def get_object(self):
        return self.request.event

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["event"] = self.request.event
        return kwargs

    def post(self, *args, **kwargs):
        if not self.request.event.current_schedule:
            messages.error(self.request, _("Please create a schedule first!"))
            return self.get(self.request, *args, **kwargs)
        form = self.get_form()
        if not form.is_valid():
            messages.error(self.request, _("Please fix the errors below."))
            return self.get(self.request, *args, **kwargs)
        form.save(user=self.request.user)
        messages.success(self.request, _("The Vimeo URLs were updated."))
        return super().get(self.request, *args, **kwargs)
