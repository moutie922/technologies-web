from datetime import timedelta

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.db.models import Q, Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from AppointmentApp.admin import AppointmentInline, _local_midnight
from AppointmentApp.models import Appointment

from .models import Doctor, Patient, Specialty, User


# --------------------------------------------------------------------------
# User : seul modèle disposant d'un formulaire de création dédié (mot de passe haché)
# --------------------------------------------------------------------------
@admin.register(User)
class CustomUserAdmin(UserAdmin):
    # Ajoute prénom, nom et e-mail au formulaire « Ajouter un utilisateur »
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Informations personnelles", {
            "classes": ("wide",),
            "fields": ("first_name", "last_name", "email"),
        }),
    )


# --------------------------------------------------------------------------
# Specialty
# --------------------------------------------------------------------------
@admin.register(Specialty)
class SpecialtyAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)
    ordering = ('name',)


# --------------------------------------------------------------------------
# Comportement commun à Doctor et Patient (qui héritent de User)
# --------------------------------------------------------------------------
class AccountProfileAdmin(admin.ModelAdmin):
    """ModelAdmin « classique » (pas UserAdmin) : le formulaire Ajouter/Modifier
    est généré par Django à partir des fieldsets. Le mot de passe n'y figure
    volontairement pas (il serait enregistré en clair) : il se définit ensuite
    depuis « Utilisateurs » (lien ajouté dans la section « Compte »)."""

    business_id_field = None  # identifiant métier figé après la création
    list_per_page = 20

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        # Pour un médecin ou un patient, le nom et le prénom sont obligatoires
        for name in ('first_name', 'last_name'):
            if name in form.base_fields:
                form.base_fields[name].required = True
        return form

    def get_readonly_fields(self, request, obj=None):
        readonly = tuple(super().get_readonly_fields(request, obj))
        if obj is not None and self.business_id_field:
            readonly += (self.business_id_field,)
        return readonly

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        # En modification, lien vers le formulaire de mot de passe de UserAdmin
        if obj is not None and request.user.has_perm('AccountApp.change_user'):
            (title, options), *others = fieldsets
            options = {**options, "fields": tuple(options["fields"]) + ("password_link",)}
            fieldsets = ((title, options), *others)
        return fieldsets

    @admin.display(description="Mot de passe")
    def password_link(self, obj):
        # NB : UserAdmin nomme cette URL « auth_user_password_change » (nom fixe dans Django)
        url = reverse('admin:auth_user_password_change', args=[obj.pk])
        state = "défini" if obj.has_usable_password() else "non défini"
        return format_html('{} — <a href="{}">définir / modifier le mot de passe</a>', state, url)

    def save_model(self, request, obj, form, change):
        if not change:
            # Compte créé sans mot de passe utilisable (jamais de mot de passe en clair)
            obj.set_unusable_password()
        super().save_model(request, obj, form, change)


# --------------------------------------------------------------------------
# Doctor
# --------------------------------------------------------------------------
@admin.register(Doctor)
class DoctorAdmin(AccountProfileAdmin):
    list_display = ('last_name', 'first_name', 'license_number', 'phone',
                    'specialties_list', 'confirmed_minutes_today')
    list_filter = ('specialties',)
    search_fields = ('license_number', 'last_name', 'first_name')
    ordering = ('last_name',)
    fieldsets = (
        ("Compte", {"fields": ("username", "first_name", "last_name", "email")}),
        ("Médecin", {"fields": ("license_number", "phone", "specialties")}),
    )
    readonly_fields = ('password_link',)
    filter_horizontal = ('specialties',)
    business_id_field = 'license_number'

    def get_queryset(self, request):
        """Annotation : durée totale des rendez-vous CONFIRMÉS du jour (en minutes)."""
        start = _local_midnight(timezone.localdate())
        today = Q(
            appointments__status=Appointment.Status.CONFIRMED,
            appointments__appointment_date__gte=start,
            appointments__appointment_date__lt=start + timedelta(days=1),
        )
        return (
            super().get_queryset(request)
            .prefetch_related('specialties')
            .annotate(_confirmed_today=Sum('appointments__duration_minutes', filter=today, default=0))
        )

    @admin.display(description="Spécialités")
    def specialties_list(self, obj):
        return ", ".join(s.name for s in obj.specialties.all()) or "—"

    @admin.display(description="Confirmé aujourd'hui", ordering='_confirmed_today')
    def confirmed_minutes_today(self, obj):
        return f"{obj._confirmed_today} min"


# --------------------------------------------------------------------------
# Patient
# --------------------------------------------------------------------------
@admin.register(Patient)
class PatientAdmin(AccountProfileAdmin):
    list_display = ('last_name', 'first_name', 'national_id', 'phone', 'birth_date')
    search_fields = ('last_name', 'first_name', 'national_id')
    ordering = ('last_name',)
    fieldsets = (
        ("Compte", {"fields": ("username", "first_name", "last_name", "email")}),
        ("Patient", {"fields": ("national_id", "phone", "birth_date")}),
    )
    readonly_fields = ('password_link',)
    inlines = [AppointmentInline]  # historique des rendez-vous dans la fiche patient
    business_id_field = 'national_id'
