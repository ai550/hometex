from django.urls import path, re_path

from editor import views

urlpatterns = [
    path("api/auth/session", views.SessionView.as_view()),
    path("api/auth/login", views.LoginView.as_view()),
    path("api/auth/logout", views.LogoutView.as_view()),
    path("api/project", views.ProjectView.as_view()),
    path("api/compile", views.CompileView.as_view()),
    re_path(r"^api/", views.ApiNotFound.as_view()),
]
