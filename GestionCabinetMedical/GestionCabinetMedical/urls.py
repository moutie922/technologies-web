from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

# Personnalisation des libellés du Dashboard Admin
admin.site.site_header = "Cabinet médical — Administration"
admin.site.site_title = "Cabinet médical"
admin.site.index_title = "Gestion des rendez-vous"

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('AccountApp.urls')),        # médecins, patients (Front-Office)
    path('rdv/', include('AppointmentApp.urls')),  # rendez-vous d'un patient
]

# Sert les ordonnances PDF téléversées (MEDIA_ROOT) en développement
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
