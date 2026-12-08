from django.urls import path

from . import views

# Préfixe « rdv/ » (voir GestionCabinetMedical/urls.py)
urlpatterns = [
    # Partie IV
    path('<int:patient_id>/', views.MesRdv, name='mes_rdv'),
    path('<int:patient_id>/<int:rdv_id>/', views.DetailRdv, name='detail_rdv_patient'),

    # Partie V
    path('detail/<int:pk>/', views.DetailRdvView.as_view(), name='detail_rdv'),
    path('<int:patient_id>/nouveau/', views.PrendreRdv.as_view(), name='prendre_rdv'),
    path('<int:patient_id>/<int:pk>/modifier/', views.UpdateRdv.as_view(), name='update_rdv'),
    path('<int:patient_id>/<int:pk>/annuler/', views.AnnulerRdv, name='annuler_rdv'),
    path('<int:patient_id>/<int:pk>/supprimer/', views.DeleteRdv.as_view(), name='delete_rdv'),
]
