from django.urls import path

from . import views

app_name = "timetable"
urlpatterns = [
    path("", views.index, name="index"),
    path("mine/", views.mine, name="mine"),
    path("teacher/<int:pk>/", views.teacher, name="teacher"),
    path("section/<int:pk>/", views.section, name="section"),
    path("loads/", views.loads, name="loads"),
]
