from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("live/", views.live, name="live"),
    path("results/", views.results, name="results"),
    path("results/img/<str:name>", views.result_img, name="result_img"),
    path("api/analyze/", views.analyze, name="analyze"),
    path("api/live/audio/", views.live_audio, name="live_audio"),
    path("api/live/frame/", views.live_frame, name="live_frame"),
    path("api/warmup/", views.warmup, name="warmup"),
    path("api/health/", views.health, name="health"),
]
