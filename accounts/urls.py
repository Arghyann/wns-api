from django.urls import path

from . import views

urlpatterns = [
    path("", views.UserListCreateView.as_view()),
    path("<int:pk>/", views.UserDetailView.as_view()),
    path("<int:pk>/password/", views.UserPasswordView.as_view()),
]
