from django.urls import path

from apps.courses.views import CourseListAPIView, CourseCreateAPIView, CourseDetailAPIView, CourseUpdateAPIView, \
    CourseDeleteAPIView

app_name = "courses"

urlpatterns = [
    path('', CourseListAPIView.as_view(), name='course-list'),
    path('create/', CourseCreateAPIView.as_view(), name='create'),
    path('<int:pk>/', CourseDetailAPIView.as_view(), name='detail'),
    path('<int:pk>/update/', CourseUpdateAPIView.as_view(), name='update'),
    path('<int:pk>/delete/', CourseDeleteAPIView.as_view(), name='delete'),
]