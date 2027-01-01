from django.db import models


class ContactMessage(models.Model):
    """A message sent through the contact form.

    Stored in addition to being emailed, so nothing is lost if delivery
    fails. Suspicious messages (`contact.spam`, ADR 0014) are stored but not
    emailed. Old messages are removed by `delete_old_contact_messages`.
    """

    name = models.CharField("Name", max_length=100)
    email = models.EmailField("E-Mail")
    message = models.TextField("Nachricht")
    created_at = models.DateTimeField("Eingegangen", auto_now_add=True)
    email_sent = models.BooleanField(
        "Per E-Mail weitergeleitet",
        default=False,
        help_text=(
            "Nein = nicht per E-Mail angekommen (verdächtig oder Versand "
            "fehlgeschlagen); bitte direkt hier lesen."
        ),
    )
    # db_default on the new fields: an image rolled back after this migration
    # (server/app/deploy.sh) can still insert messages without them.
    suspicious = models.BooleanField(
        "Verdächtig",
        default=False,
        db_default=False,
        help_text=(
            "Ja = sieht nach Spam aus und wurde deshalb nicht per E-Mail "
            "weitergeleitet. Echte Anfragen mit der Aktion «Per E-Mail "
            "weiterleiten» weiterleiten, Spam löschen."
        ),
    )
    suspicion_reasons = models.TextField(
        "Gründe für den Verdacht", blank=True, default="", db_default=""
    )
    # Keyed hash of the sender's IP address (`contact.spam.client_hash`) for
    # the rate limit; the address itself is not stored.
    client_hash = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_default="",
        db_index=True,
        editable=False,
    )

    class Meta:
        verbose_name = "Kontaktanfrage"
        verbose_name_plural = "Kontaktanfragen"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} <{self.email}>"
