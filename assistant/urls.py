from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("papers.urls")),
    # the uploaded pdfs, served by the app itself. put a web server in front
    # of /media/ if the shelf ever grows beyond a few hundred papers
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
