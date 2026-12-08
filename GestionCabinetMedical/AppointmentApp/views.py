from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, UpdateView

from AccountApp.models import Doctor, Patient

from .models import Appointment


# ---------------------------------------------------------------------------
# Partie IV — vues fonctions (le patient est identifié par <int:patient_id>)
# ---------------------------------------------------------------------------
def MesRdv(request, patient_id):
    """IV.6 — tous les rendez-vous d'un patient, triés par appointment_date."""
    try:
        patient = Patient.objects.get(pk=patient_id)
    except Patient.DoesNotExist:
        raise Http404("Ce patient n'existe pas.")
    rendez_vous = (
        Appointment.objects.filter(patient=patient)
        .select_related('doctor')
        .order_by('appointment_date')
    )
    return render(request, 'AppointmentApp/mes_rdv.html', {
        'patient': patient,
        'rendez_vous': rendez_vous,
    })


def DetailRdv(request, patient_id, rdv_id):
    """IV.7 — détail d'un rendez-vous ; Http404 s'il n'existe pas
    ou s'il n'appartient pas à ce patient."""
    try:
        rdv = Appointment.objects.select_related('doctor', 'patient').get(
            pk=rdv_id, patient_id=patient_id)
    except Appointment.DoesNotExist:
        raise Http404("Ce rendez-vous n'existe pas pour ce patient.")
    return render(request, 'AppointmentApp/detail_rdv.html', {'rdv': rdv, 'patient': rdv.patient})


# ---------------------------------------------------------------------------
# Partie V — vues génériques et formulaires
# ---------------------------------------------------------------------------
class DetailRdvView(DetailView):
    """V.10 — DetailRdv réécrite avec DetailView (route detail/<int:pk>/).
    C'est la cible de Appointment.get_absolute_url()."""
    queryset = Appointment.objects.select_related('doctor', 'patient')
    template_name = 'AppointmentApp/detail_rdv.html'
    context_object_name = 'rdv'

    def get_context_data(self, **kwargs):
        kwargs['patient'] = self.object.patient
        return super().get_context_data(**kwargs)


class PatientMixin:
    """Charge le patient désigné par <int:patient_id> dans l'URL (404 s'il n'existe pas)."""

    def dispatch(self, request, *args, **kwargs):
        self.patient = get_object_or_404(Patient, pk=kwargs['patient_id'])
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        kwargs.setdefault('patient', self.patient)
        return super().get_context_data(**kwargs)


class DateTimeLocalMixin:
    """Affiche appointment_date avec le sélecteur natif date + heure du navigateur."""

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields['appointment_date'].widget = forms.DateTimeInput(
            attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M')
        form.fields['appointment_date'].help_text = "Date et heure postérieures à maintenant."
        return form


class PrendreRdv(PatientMixin, DateTimeLocalMixin, CreateView):
    """V.11 — prise de rendez-vous : le patient vient de l'URL, pas du formulaire."""
    model = Appointment
    fields = ['doctor', 'appointment_date', 'reason']
    template_name = 'AppointmentApp/rdv_form.html'

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields['doctor'].queryset = Doctor.objects.order_by('last_name', 'first_name')
        return form

    def form_valid(self, form):
        form.instance.patient = self.patient                  # patient de l'URL
        form.instance.status = Appointment.Status.PENDING     # « En attente »
        messages.success(self.request, "Rendez-vous enregistré : il est en attente de confirmation.")
        return super().form_valid(form)
    # Pas de success_url : Django redirige vers rdv.get_absolute_url()


class UpdateRdv(PatientMixin, DateTimeLocalMixin, UpdateView):
    """V.12 — modification (date, motif) tant que le rendez-vous est « En attente ».
    Le statut n'est pas dans fields : le patient ne peut pas le modifier."""
    model = Appointment
    fields = ['appointment_date', 'reason']
    template_name = 'AppointmentApp/rdv_form.html'
    queryset = Appointment.objects.filter(status=Appointment.Status.PENDING)

    def get_queryset(self):
        # Un rendez-vous non « En attente », ou d'un autre patient -> 404
        return super().get_queryset().filter(patient=self.patient)

    def form_valid(self, form):
        # doctor n'est pas dans le formulaire : le ModelForm ignore donc la
        # UniqueConstraint (doctor, appointment_date). On la vérifie explicitement.
        try:
            form.instance.validate_constraints()
        except ValidationError as error:
            form.add_error(None, error)
            return self.form_invalid(form)
        messages.success(self.request, "Rendez-vous modifié.")
        return super().form_valid(form)


@require_POST
def AnnulerRdv(request, patient_id, pk):
    """V.13 — bouton « Annuler » (POST + csrf_token) : le statut passe à « Annulé »."""
    rdv = get_object_or_404(Appointment, pk=pk, patient_id=patient_id)
    if rdv.status != Appointment.Status.CANCELLED:
        rdv.status = Appointment.Status.CANCELLED
        rdv.save(update_fields=['status', 'updated_at'])  # save() n'appelle pas clean()
        messages.info(request, "Le rendez-vous a été annulé.")
    return redirect('mes_rdv', patient_id=patient_id)


class DeleteRdv(PatientMixin, DeleteView):
    """V.14 — suppression après une page de confirmation, puis retour à la liste des patients."""
    model = Appointment
    template_name = 'AppointmentApp/rdv_confirm_delete.html'
    context_object_name = 'rdv'
    success_url = reverse_lazy('list_patient')

    def get_queryset(self):
        return super().get_queryset().filter(patient=self.patient)

    def form_valid(self, form):
        if self.object.prescription:
            self.object.prescription.delete(save=False)  # supprime aussi le PDF du disque
        messages.success(self.request, "Le rendez-vous a été supprimé.")
        return super().form_valid(form)
