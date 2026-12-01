from django.urls import path

from . import views

urlpatterns = [
    path("warehouse/map/", views.MapView.as_view()),
    path("warehouse/load/", views.LoadView.as_view()),
    path("warehouse/unload/", views.UnloadView.as_view()),
    path("pallets/", views.PalletListView.as_view()),
    path("pallets/<int:pk>/", views.PalletDetailView.as_view()),
    path("shuttle/", views.ShuttleView.as_view()),
    path("dashboard/", views.DashboardView.as_view()),
]
