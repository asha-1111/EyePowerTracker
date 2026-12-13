from django.contrib import admin
from django.urls import include, path

from screening import views as screening_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('django.contrib.auth.urls')),
    path('', include('screening.urls')),
]

handler400 = screening_views.custom_400
handler403 = screening_views.custom_403
handler404 = screening_views.custom_404
handler500 = screening_views.custom_500
