from datetime import datetime, time, timedelta

from django.contrib import admin, messages
from django.utils import timezone

from .models import Appointment


def _local_midnight(day):
    """Minuit (heure locale, datetime « aware ») du jour donné."""
    return timezone.make_aware(datetime.combine(day, time.min))


class DateRangeFilter(admin.SimpleListFilter):
    """Filtre personnalisé sur la date du rendez-vous :
    « Aujourd'hui », « Cette semaine » (lundi → dimanche) et « À venir »."""
    title = "date du rendez-vous"
    parameter_name = 'periode'

    def lookups(self, request, model_admin):
        return (
            ('today', "Aujourd'hui"),
            ('week', "Cette semaine"),
            ('upcoming', "À venir"),
        )

    def queryset(self, request, queryset):
        today = timezone.localdate()
        if self.value() == 'today':
            start = _local_midnight(today)
            return queryset.filter(appointment_date__gte=start,
                                   appointment_date__lt=start + timedelta(days=1))
        if self.value() == 'week':
            monday = today - timedelta(days=today.weekday())
            start = _local_midnight(monday)
            return queryset.filter(appointment_date__gte=start,
                                   appointment_date__lt=start + timedelta(days=7))
        if self.value() == 'upcoming':
            return queryset.filter(appointment_date__gte=timezone.now())
        return queryset  # « Tout »


class AppointmentInline(admin.StackedInline):
    """Historique des rendez-vous, affiché dans la fiche du patient
    (importé dans AccountApp/admin.py -> PatientAdmin.inlines)."""
    model = Appointment
    fk_name = 'patient'
    extra = 0
    fields = (('doctor', 'appointment_date'), ('duration_minutes', 'status'),
              'reason', 'prescription')
    autocomplete_fields = ('doctor',)
    ordering = ('-appointment_date',)
    show_change_link = True


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('appointment_date', 'doctor', 'patient', 'duration_minutes', 'status')
    list_filter = ('status', 'doctor', DateRangeFilter)
    search_fields = (
        'patient__last_name',
        'patient__national_id',
        'doctor__last_name',
        'doctor__license_number',
    )
    ordering = ('-appointment_date',)
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ("Participants", {"fields": ("doctor", "patient")}),
        ("Planification", {"fields": ("appointment_date", "duration_minutes", "status")}),
        ("Dossier", {"fields": ("reason", "prescription")}),
        ("Suivi", {"fields": ("created_at", "updated_at")}),
    )
    actions = ['confirm_appointments', 'cancel_appointments']

    # Pour aller plus loin
    autocomplete_fields = ('doctor', 'patient')  # exige search_fields dans DoctorAdmin/PatientAdmin
    list_select_related = ('doctor', 'patient')
    list_per_page = 20
    date_hierarchy = 'appointment_date'

    # queryset.update() : une seule requête SQL, sans save() ni clean() ->
    # fonctionne aussi sur un rendez-vous passé. auto_now n'étant pas déclenché
    # par update(), on met à jour updated_at explicitement.
    @admin.action(description="Confirmer les rendez-vous sélectionnés", permissions=['change'])
    def confirm_appointments(self, request, queryset):
        updated = queryset.update(status=Appointment.Status.CONFIRMED, updated_at=timezone.now())
        self.message_user(request, f"{updated} rendez-vous confirmé(s).", messages.SUCCESS)

    @admin.action(description="Annuler les rendez-vous sélectionnés", permissions=['change'])
    def cancel_appointments(self, request, queryset):
        updated = queryset.update(status=Appointment.Status.CANCELLED, updated_at=timezone.now())
        self.message_user(request, f"{updated} rendez-vous annulé(s).", messages.WARNING)
