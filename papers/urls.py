from django.urls import path

from . import views

urlpatterns = [
    # html pages
    path("", views.index, name="index"),
    path("upload/", views.upload, name="upload"),
    path("paper/<int:pk>/", views.detail, name="detail"),
    path("chat/", views.chat_page, name="chat"),
    path("metrics/", views.metrics_page, name="metrics"),
    # rest api
    path("api/papers/", views.papers_collection, name="papers_collection"),
    path("api/papers/<int:pk>/", views.paper_resource, name="paper_resource"),
    path("api/papers/<int:pk>/steps/<str:step>/", views.paper_step, name="paper_step"),
    path("api/chat/", views.chat, name="chat_api"),
    path("api/metrics/", views.metrics_api, name="metrics_api"),
]
