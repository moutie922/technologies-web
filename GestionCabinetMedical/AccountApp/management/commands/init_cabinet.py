"""Initialisation rapide du cabinet (raccourci des étapes III.5 et III.6).

    python manage.py init_cabinet          # groupe « Secrétaires » + compte secretaire1
    python manage.py init_cabinet --demo   # + 6 spécialités, 5 médecins, 5 patients, 10 RDV

La commande est idempotente : on peut la relancer sans créer de doublons.
Les étapes restent réalisables à la main depuis le Dashboard (c'est l'objectif
pédagogique) ; cette commande sert à tester rapidement.
"""
from datetime import date, datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from AccountApp.models import Doctor, Patient, Specialty
from AppointmentApp.models import Appointment

SECRETARY_GROUP = "Secrétaires"
SECRETARY_PERMISSIONS = [
    # view / add / change sur Appointment (pas de delete)
    ('AppointmentApp', 'view_appointment'),
    ('AppointmentApp', 'add_appointment'),
    ('AppointmentApp', 'change_appointment'),
    # view seulement sur Doctor, Patient, Specialty
    ('AccountApp', 'view_doctor'),
    ('AccountApp', 'view_patient'),
    ('AccountApp', 'view_specialty'),
]

SPECIALTIES = ["Cardiologie", "Dermatologie", "Gynécologie",
               "Médecine générale", "Ophtalmologie", "Pédiatrie"]

DOCTORS = [
    # username, prénom, nom, n° ordre, téléphone, spécialités
    ("dr.bensalah", "Ahmed", "Ben Salah", "TN1001", "71123456", ["Cardiologie"]),
    ("dr.trabelsi", "Leila", "Trabelsi", "TN1002", "71234567", ["Dermatologie"]),
    ("dr.gharbi", "Mehdi", "Gharbi", "TN1003", "71345678", ["Pédiatrie", "Médecine générale"]),
    ("dr.jaziri", "Sonia", "Jaziri", "TN1004", "71456789", ["Gynécologie"]),
    ("dr.hammami", "Karim", "Hammami", "TN1005", "71567890", ["Ophtalmologie", "Médecine générale"]),
]

PATIENTS = [
    # username, prénom, nom, CIN, téléphone, date de naissance
    ("p.benali", "Sara", "Ben Ali", "09876543", "98123456", date(1990, 4, 12)),
    ("p.mansour", "Youssef", "Mansour", "08765432", "98234567", date(1985, 11, 3)),
    ("p.khelifi", "Amira", "Khelifi", "07654321", "98345678", date(2001, 7, 25)),
    ("p.chaabane", "Omar", "Chaabane", "06543210", "98456789", date(1978, 1, 30)),
    ("p.mejri", "Ines", "Mejri", "05432109", "98567890", date(2015, 9, 8)),
]

# (décalage en jours, heure, minute, n° médecin, n° patient, motif, statut, durée)
APPOINTMENTS = [
    (-30, 9, 0, 3, 0, "Bilan ophtalmologique annuel", "CONFIRMED", 30),
    (-7, 15, 0, 1, 3, "Contrôle d'un grain de beauté", "CANCELLED", 30),
    (-1, 14, 0, 2, 0, "Fièvre persistante", "CONFIRMED", 30),
    (0, 9, 0, 0, 0, "Douleurs thoraciques à l'effort", "CONFIRMED", 30),
    (0, 10, 0, 0, 1, "Suivi hypertension", "CONFIRMED", 45),
    (0, 11, 0, 1, 2, "Eczéma", "PENDING", 30),
    (1, 9, 30, 3, 4, "Consultation de suivi", "PENDING", 30),
    (2, 16, 0, 4, 1, "Renouvellement d'ordonnance", "PENDING", 20),
    (3, 8, 30, 0, 2, "Électrocardiogramme de contrôle", "CONFIRMED", 60),
    (10, 10, 0, 2, 4, "Vaccination", "PENDING", 15),
]


class Command(BaseCommand):
    help = "Crée le groupe « Secrétaires », le compte secretaire1 et (option --demo) des données de test."

    def add_arguments(self, parser):
        parser.add_argument('--demo', action='store_true',
                            help="Ajoute aussi les spécialités, médecins, patients et rendez-vous de démonstration.")
        parser.add_argument('--password', default='Secretaire#2026',
                            help="Mot de passe de secretaire1 (défaut : Secretaire#2026).")

    @transaction.atomic
    def handle(self, *args, **options):
        self._create_secretaries(options['password'])
        if options['demo']:
            self._create_demo_data()
        self.stdout.write(self.style.SUCCESS("Initialisation terminée."))

    # ------------------------------------------------------------------
    def _create_secretaries(self, password):
        group, _ = Group.objects.get_or_create(name=SECRETARY_GROUP)
        perms = [Permission.objects.get(content_type__app_label=app, codename=code)
                 for app, code in SECRETARY_PERMISSIONS]
        group.permissions.set(perms)

        User = get_user_model()
        user, created = User.objects.get_or_create(
            username='secretaire1',
            defaults={'first_name': 'Nadia', 'last_name': 'Secrétaire',
                      'email': 'secretaire1@cabinet.tn'},
        )
        user.is_staff = True        # « Statut équipe » : accès au Dashboard
        user.is_superuser = False   # pas « Statut super-utilisateur »
        if created:
            user.set_password(password)  # mot de passe haché
        user.save()
        user.groups.add(group)
        self.stdout.write(f"Groupe « {SECRETARY_GROUP} » ({len(perms)} permissions) "
                          f"et compte secretaire1 {'créé' if created else 'mis à jour'}.")

    # ------------------------------------------------------------------
    def _create_demo_data(self):
        specialties = {name: Specialty.objects.get_or_create(name=name)[0] for name in SPECIALTIES}

        doctors = []
        for username, first, last, license_number, phone, specs in DOCTORS:
            doctor = Doctor.objects.filter(username=username).first()
            if doctor is None:
                doctor = Doctor(username=username, first_name=first, last_name=last,
                                email=f"{username}@cabinet.tn",
                                license_number=license_number, phone=phone)
                doctor.set_unusable_password()
                doctor.full_clean()
                doctor.save()
            doctor.specialties.set([specialties[s] for s in specs])
            doctors.append(doctor)

        patients = []
        for username, first, last, cin, phone, birth in PATIENTS:
            patient = Patient.objects.filter(username=username).first()
            if patient is None:
                patient = Patient(username=username, first_name=first, last_name=last,
                                  email=f"{username}@mail.tn",
                                  national_id=cin, phone=phone, birth_date=birth)
                patient.set_unusable_password()
                patient.full_clean()
                patient.save()
            patients.append(patient)

        today = timezone.localdate()
        created = 0
        for offset, hour, minute, d, p, reason, status, duration in APPOINTMENTS:
            when = timezone.make_aware(datetime.combine(today + timedelta(days=offset), time(hour, minute)))
            # save() (et non full_clean()) : l'historique contient des RDV passés
            _, was_created = Appointment.objects.get_or_create(
                doctor=doctors[d], appointment_date=when,
                defaults={'patient': patients[p], 'reason': reason,
                          'status': status, 'duration_minutes': duration},
            )
            created += was_created

        self.stdout.write(f"Données de démo : {len(specialties)} spécialités, {len(doctors)} médecins, "
                          f"{len(patients)} patients, {created} nouveaux rendez-vous.")
