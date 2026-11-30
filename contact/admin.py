from django.contrib import admin, messages

from .models import ContactMessage
from .views import forward_by_email


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    """Read-only archive of contact form messages.

    Suspicious messages (ADR 0014) are not emailed automatically; editors
    check them here and forward real requests with an action.
    """

    list_display = ["name", "email", "created_at", "suspicious", "email_sent"]
    list_filter = ["suspicious", "email_sent"]
    search_fields = ["name", "email", "message"]
    date_hierarchy = "created_at"
    readonly_fields = [
        "name",
        "email",
        "message",
        "created_at",
        "suspicious",
        "suspicion_reasons",
        "email_sent",
    ]
    fields = readonly_fields
    actions = ["forward"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        # Viewing is allowed via the view permission; nothing can be edited.
        return False

    # Whoever may read a message may also send it on to the association's
    # inbox; the message itself stays unchanged apart from `email_sent`.
    @admin.action(
        description="Per E-Mail weiterleiten (echte Anfrage)",
        permissions=["view"],
    )
    def forward(self, request, queryset):
        sent = failed = skipped = 0
        for contact_message in queryset:
            if contact_message.email_sent:
                skipped += 1
            elif forward_by_email(contact_message):
                contact_message.email_sent = True
                contact_message.save(update_fields=["email_sent"])
                sent += 1
            else:
                failed += 1
        if sent:
            self.message_user(
                request,
                f"{sent} Anfrage(n) per E-Mail weitergeleitet.",
                messages.SUCCESS,
            )
        if skipped:
            self.message_user(
                request,
                f"{skipped} Anfrage(n) waren schon weitergeleitet und wurden "
                "nicht nochmals verschickt.",
                messages.INFO,
            )
        if failed:
            self.message_user(
                request,
                f"{failed} Anfrage(n) konnten nicht verschickt werden. Bitte "
                "später nochmals versuchen oder direkt antworten.",
                messages.ERROR,
            )
