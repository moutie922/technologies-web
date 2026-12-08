from django.urls import path, re_path

from . import views

urlpatterns = [
    path('', views.accueil, name='accueil'),

    # IV.2 — vue simple, paramètre récupéré avec le convertisseur <str:classe>
    path('bonjour/<str:classe>/', views.bonjour, name='bonjour'),

    # IV.3 (vue fonction) puis V.8 (ListView) : même gabarit
    path('medecins/', views.ListMedecinView.as_view(), name='list_medecin'),
    path('medecins/v1/', views.ListMedecin, name='list_medecin_fonction'),

    # IV.4 — route déclarée avec re_path() et une expression régulière
    re_path(r'^medecin/(?P<doctor_id>[0-9]+)/$', views.DetailMedecin, name='detail_medecin'),

    # IV.5
    path('patients/', views.ListPatient, name='list_patient'),
]
