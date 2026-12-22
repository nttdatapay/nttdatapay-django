from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("response/", views.handle_response, name="response"),
]
