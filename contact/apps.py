from django.apps import AppConfig


class ContactConfig(AppConfig):
    name = "contact"
    verbose_name = "Kontakt"

    def ready(self):
        from . import checks  # noqa: F401  (registers the system check)
