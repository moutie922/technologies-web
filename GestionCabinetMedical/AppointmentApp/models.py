from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Appointment(models.Model):
    """Rendez-vous : entité associative autonome (son propre id + 2 FK simples)."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'En attente'
        CONFIRMED = 'CONFIRMED', 'Confirmé'
        CANCELLED = 'CANCELLED', 'Annulé'

    reason = models.TextField("motif")
    prescription = models.FileField(
        "ordonnance (PDF)",
        upload_to='prescriptions/',
        blank=True,  # déposée par le médecin après la consultation
        validators=[FileExtensionValidator(allowed_extensions=['pdf'])],
    )
    status = models.CharField(
        "statut",
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    duration_minutes = models.PositiveIntegerField("durée (minutes)", default=30)
    appointment_date = models.DateTimeField("date du rendez-vous")
    created_at = models.DateTimeField("créé le", auto_now_add=True)
    updated_at = models.DateTimeField("modifié le", auto_now=True)

    # Deux relations one-to-many indépendantes (ni ManyToMany, ni through)
    doctor = models.ForeignKey(
        'AccountApp.Doctor',
        on_delete=models.CASCADE,
        related_name='appointments',
        verbose_name="médecin",
    )
    patient = models.ForeignKey(
        'AccountApp.Patient',
        on_delete=models.CASCADE,
        related_name='appointments',
        verbose_name="patient",
    )

    class Meta:
        verbose_name = "Rendez-vous"
        verbose_name_plural = "Rendez-vous"
        ordering = ['appointment_date']
        constraints = [
            # Un même médecin ne peut pas avoir deux RDV à la même date/heure
            models.UniqueConstraint(
                fields=['doctor', 'appointment_date'],
                name='unique_doctor_appointment_date',
                violation_error_message="Ce médecin a déjà un rendez-vous à cette date et heure.",
            ),
        ]
        # NB : la règle « appointment_date > maintenant » n'est PAS un CheckConstraint
        # (une contrainte SQL ne peut pas dépendre de l'heure courante) -> clean().

    def clean(self):
        """appointment_date doit être postérieure à maintenant, à la création
        ou lorsque la date est modifiée : un RDV passé reste modifiable
        (confirmation, annulation, ajout de l'ordonnance…)."""
        super().clean()
        if self.appointment_date is None:
            return
        date_changed = True
        if self.pk:
            old_date = (
                Appointment.objects.filter(pk=self.pk)
                .values_list('appointment_date', flat=True)
                .first()
            )
            date_changed = old_date != self.appointment_date
        if date_changed and self.appointment_date <= timezone.now():
            raise ValidationError(
                {'appointment_date': "La date du rendez-vous doit être postérieure "
                                     "à la date et l'heure actuelles."}
            )

    def get_absolute_url(self):
        """URL canonique d'un rendez-vous : la vue « DetailRdv » (DetailView, partie V)."""
        return reverse('detail_rdv', kwargs={'pk': self.pk})

    def __str__(self):
        local_date = timezone.localtime(self.appointment_date) if self.appointment_date else None
        date_txt = f"{local_date:%d/%m/%Y %H:%M}" if local_date else "date non définie"
        return f"{self.patient} → {self.doctor} le {date_txt}"
