import logging

from django.conf import settings
from django.contrib import messages
from django.core.mail import EmailMessage
from django.http import JsonResponse
from django.shortcuts import redirect
from django.template.loader import render_to_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import FormView

from pages.views import PageMixin

from . import altcha, spam
from .forms import ContactForm
from .models import ContactMessage

logger = logging.getLogger(__name__)

SUCCESS_MESSAGE = "Vielen Dank für deine Nachricht! Wir melden uns so bald wie möglich."


def forward_by_email(contact_message):
    """Email the message to the association. Returns True on success."""
    recipients = settings.CONTACT_RECIPIENTS
    if not recipients:
        logger.error(
            "CONTACT_RECIPIENTS is not configured; message %s not sent",
            contact_message.pk,
        )
        return False
    email = EmailMessage(
        subject=f"Kontaktformular vrobot.ch: {contact_message.name}",
        body=render_to_string("contact/email.txt", {"msg": contact_message}),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients,
        # Answering the email goes to the sender; From stays our own address
        # so SPF/DKIM pass (ADR 0010).
        reply_to=[contact_message.email],
    )
    try:
        email.send()
    except Exception:
        logger.exception("Sending contact message %s failed", contact_message.pk)
        return False
    return True


@require_GET
@never_cache
def altcha_challenge(request):
    """A fresh ALTCHA challenge for the widget (no cookies, no session)."""
    return JsonResponse(altcha.create_challenge())


class ContactView(PageMixin, FormView):
    """The "Kontakt" page: page content plus the contact form."""

    page_slug = "kontakt"
    template_name = "contact/contact.html"
    form_class = ContactForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # For the privacy note below the form.
        context["retention_days"] = settings.CONTACT_MESSAGE_RETENTION_DAYS
        context["suspicious_retention_days"] = (
            settings.CONTACT_SUSPICIOUS_RETENTION_DAYS
        )
        return context

    def form_invalid(self, form):
        if form.altcha_failure:
            # Not stored; the sender sees the hint that JavaScript is needed.
            logger.info("Contact form: submission discarded: %s", form.altcha_failure)
        return super().form_invalid(form)

    def form_valid(self, form):
        # Same response in every case (no feedback for bots).
        messages.success(self.request, SUCCESS_MESSAGE)
        if form.discard_reasons:
            logger.info(
                "Contact form: bot submission discarded: %s",
                "; ".join(form.discard_reasons),
            )
            return redirect(self.request.path)

        ip_hash = spam.client_hash(spam.client_ip(self.request))
        previous = spam.recent_count(ip_hash)
        if previous >= spam.FLOOD_LIMIT:
            logger.warning(
                "Contact form: flood from one client (%s messages in %s), "
                "submission not stored",
                previous,
                spam.RATE_WINDOW,
            )
            return redirect(self.request.path)

        reasons = form.suspicion_reasons + spam.request_reasons(self.request, previous)
        data = form.cleaned_data
        contact_message = ContactMessage.objects.create(
            name=data["name"],
            email=data["email"],
            message=data["message"],
            suspicious=bool(reasons),
            suspicion_reasons="\n".join(reasons),
            client_hash=ip_hash,
        )
        if reasons:
            logger.info(
                "Contact message %s marked suspicious, not emailed: %s",
                contact_message.pk,
                "; ".join(reasons),
            )
        elif forward_by_email(contact_message):
            contact_message.email_sent = True
            contact_message.save(update_fields=["email_sent"])
        return redirect(self.request.path)
