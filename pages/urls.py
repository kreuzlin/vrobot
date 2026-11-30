from django.urls import path

from contact.views import ContactView, altcha_challenge

from .views import JoinView, PageView

app_name = "pages"

urlpatterns = [
    path("ueber-uns/", PageView.as_view(page_slug="ueber-uns"), name="about"),
    path("mitmachen/", JoinView.as_view(), name="join"),
    # Page content plus the contact form (contact app).
    path("kontakt/", ContactView.as_view(), name="contact"),
    # Proof-of-work challenge for the contact form (ADR 0015).
    path("kontakt/altcha/", altcha_challenge, name="contact_altcha"),
]
