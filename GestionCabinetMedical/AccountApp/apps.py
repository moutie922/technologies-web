from django.apps import AppConfig


class AccountappConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "AccountApp"
    verbose_name = "Comptes (médecins, patients, spécialités)"
