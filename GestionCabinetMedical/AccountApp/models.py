from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator, RegexValidator
from django.db import models
from django.utils import timezone

# Validateur réutilisable : exactement 8 chiffres (téléphone, CIN)
eight_digits_validator = RegexValidator(
    regex=r'^\d{8}$',
    message="Ce champ doit contenir exactement 8 chiffres.",
)


def validate_past_date(value):
    """La date (de naissance) doit être strictement antérieure à aujourd'hui."""
    if value >= timezone.localdate():
        raise ValidationError(
            "La date de naissance doit être antérieure à la date du jour.",
            code='date_not_in_past',
        )


class User(AbstractUser):
    """Modèle utilisateur personnalisé : point d'extension du projet.

    Hérite d'AbstractUser (username, password, email, first_name, last_name…)
    sans rien ajouter. Déclaré dans settings.AUTH_USER_MODEL avant toute migration.
    """
    pass


class Specialty(models.Model):
    """Liste ouverte de spécialités (Cardiologie, Dermatologie, Pédiatrie…)."""
    name = models.CharField("nom", max_length=100, unique=True)

    class Meta:
        verbose_name = "Spécialité"
        verbose_name_plural = "Spécialités"
        ordering = ['name']

    def __str__(self):
        return self.name


class Doctor(User):
    """Médecin — héritage multi-tables de User (lien user_ptr, même pk)."""
    license_number = models.CharField(
        "numéro d'inscription à l'ordre",
        max_length=6,
        unique=True,
        validators=[MinLengthValidator(6)],
    )
    phone = models.CharField("téléphone", max_length=8, validators=[eight_digits_validator])
    # ManyToManyField simple : aucune donnée portée par la relation -> pas de through
    specialties = models.ManyToManyField(
        Specialty,
        related_name='doctors',
        blank=True,
        verbose_name="spécialités",
    )

    class Meta:
        verbose_name = "Médecin"
        verbose_name_plural = "Médecins"

    def __str__(self):
        return f"Dr {self.first_name} {self.last_name}".strip()


class Patient(User):
    """Patient — héritage multi-tables de User (lien user_ptr, même pk)."""
    national_id = models.CharField(
        "CIN",
        max_length=8,
        unique=True,
        validators=[eight_digits_validator],
    )
    phone = models.CharField("téléphone", max_length=8, validators=[eight_digits_validator])
    birth_date = models.DateField("date de naissance", validators=[validate_past_date])

    class Meta:
        verbose_name = "Patient"
        verbose_name_plural = "Patients"

    def __str__(self):
        return f"{self.first_name} {self.last_name}".strip()
