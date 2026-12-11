from django.urls import path

from . import views

app_name = "shows"

urlpatterns = [
    path("", views.ShowListView.as_view(), name="show_list"),
    path("series/<slug:slug>/", views.series_detail, name="series_detail"),
    path("shows/<slug:slug>/", views.show_detail, name="show_detail"),
    path("shows/<slug:slug>/ep/<int:number>/", views.EpisodeDetailView.as_view(), name="episode_detail"),
    path("participants/<int:pk>/", views.ParticipantDetailView.as_view(), name="participant_detail"),
    path("participants/<int:pk>/suggest-photo/", views.suggest_photo, name="suggest_photo"),
    path("photos/review/", views.photo_review, name="photo_review"),
    path("photos/suggestions/<int:pk>/vote/", views.vote_photo, name="vote_photo"),
    path("api/progress/", views.set_progress, name="set_progress"),
    path("api/progress/sync/", views.sync_progress, name="sync_progress"),
]
