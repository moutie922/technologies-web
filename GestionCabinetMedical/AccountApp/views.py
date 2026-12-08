from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils.html import escape
from django.views.generic import ListView

from .models import Doctor, Patient


def accueil(request):
    """Page d'accueil du Front-Office (liens vers les listes)."""
    return render(request, 'AccountApp/accueil.html', {
        'nb_medecins': Doctor.objects.count(),
        'nb_patients': Patient.objects.count(),
    })


# ---------------------------------------------------------------------------
# Partie IV — vues fonctions
# ---------------------------------------------------------------------------
def bonjour(request, classe):
    """IV.2 — « Bonjour <classe> » renvoyé directement par HttpResponse().
    escape() : la valeur vient de l'URL, on l'échappe avant de l'insérer dans du HTML."""
    return HttpResponse(f"Bonjour {escape(classe)}")


def ListMedecin(request):
    """IV.3 — liste des médecins et de leurs spécialités (render + context)."""
    medecins = Doctor.objects.all()
    context = {'medecins': medecins, 'version': "vue fonction (partie IV)"}
    return render(request, 'AccountApp/list_medecin.html', context)


def DetailMedecin(request, doctor_id):
    """IV.4 — informations, spécialités et rendez-vous d'un médecin (Http404 sinon)."""
    try:
        medecin = Doctor.objects.get(pk=doctor_id)
    except Doctor.DoesNotExist:
        raise Http404("Ce médecin n'existe pas.")
    rendez_vous = medecin.appointments.select_related('patient').order_by('appointment_date')
    return render(request, 'AccountApp/detail_medecin.html', {
        'medecin': medecin,
        'rendez_vous': rendez_vous,
    })


def ListPatient(request):
    """IV.5 — liste des patients ; chaque ligne mène à « Mes rendez-vous »."""
    patients = Patient.objects.order_by('last_name', 'first_name')
    return render(request, 'AccountApp/list_patient.html', {'patients': patients})


# ---------------------------------------------------------------------------
# Partie V — vue générique
# ---------------------------------------------------------------------------
class ListMedecinView(ListView):
    """V.8 — ListMedecin réécrite avec ListView, en réutilisant le gabarit de la partie IV."""
    queryset = Doctor.objects.prefetch_related('specialties').order_by('last_name', 'first_name')
    template_name = 'AccountApp/list_medecin.html'
    context_object_name = 'medecins'
    extra_context = {'version': "ListView (partie V)"}
