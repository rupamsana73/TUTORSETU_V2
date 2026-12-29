from django.views.generic import TemplateView
from django.urls import path

from locations.search import catalog
from . import community, social, views

app_name = "core"

urlpatterns = [
    path("privacy/", TemplateView.as_view(template_name="core/privacy.html"), name="privacy"),
    path("terms/", TemplateView.as_view(template_name="core/terms.html"), name="terms"),
    path("posts/new/", social.publish, name="publish"),
    path("posts/<int:pk>/", social.thread, name="thread"),
    path("posts/<int:pk>/comment/", social.comment, name="comment"),
    path("posts/<int:pk>/<str:action>/", social.react, name="react"),
    path("comments/<int:pk>/delete/", social.remove_comment, name="remove_comment"),
    path("members/<int:pk>/<str:action>/", social.relationship, name="relationship"),
    path("members/blocked/", social.blocks, name="blocks"),
    path("community/", community.directory, name="community"),
    path("community/visibility/", community.visibility, name="community_visibility"),
    path("community/<int:pk>/", community.profile, name="community_profile"),
    path("community/<int:pk>/message/", community.connect, name="community_connect"),
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("how-it-works/", views.how_it_works, name="how_it_works"),
    path("become-a-tutor/", views.become_a_tutor, name="become_a_tutor"),
    path("subjects/", views.subjects, name="subjects"),
    path("subjects/<slug:slug>/", views.subject_detail, name="subject_detail"),
    path("locations/catalog/", catalog, name="area_catalog"),
    path("locations/", views.locations, name="locations"),
    path("locations/<slug:slug>/", views.location_detail, name="location_detail"),
]
