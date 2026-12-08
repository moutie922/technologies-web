# Gestion des Rendez-vous d'un Cabinet Médical (3A50)

Étude de cas Django 5.2 (LTS), AU 2026-2027. Ce dépôt est la **version complète** des parties I à V :

* I et II : mise en place du projet et génération de la base de données ;
* III : Back-Office avec Django Admin ;
* IV : Front-Office avec des vues fonctions et des gabarits ;
* V : vues génériques et formulaires (CRUD des rendez-vous).

## Structure

```
GestionCabinetMedical/          configuration du projet (settings.py, urls.py avec include())
templates/base.html             gabarit commun (menu, messages, styles)
AccountApp/
    models.py                   User (AbstractUser), Specialty, Doctor(User), Patient(User)
    admin.py                    CustomUserAdmin, SpecialtyAdmin, DoctorAdmin, PatientAdmin
    urls.py, views.py           bonjour, ListMedecin / ListMedecinView, DetailMedecin, ListPatient
    templates/AccountApp/       accueil, list_medecin, detail_medecin, list_patient
    management/commands/
        init_cabinet.py         groupe « Secrétaires », secretaire1, données de démo
    tests.py
AppointmentApp/
    models.py                   Appointment (+ Status, UniqueConstraint, clean(), get_absolute_url())
    admin.py                    AppointmentAdmin, AppointmentInline, DateRangeFilter, actions
    urls.py, views.py           MesRdv, DetailRdv / DetailRdvView, PrendreRdv, UpdateRdv, AnnulerRdv, DeleteRdv
    templates/AppointmentApp/   mes_rdv, detail_rdv, rdv_form, rdv_confirm_delete
    tests.py
3A50.sqlite3                    base de données (nom = nom de la classe), créée par migrate
media/prescriptions/            ordonnances PDF téléversées (créé automatiquement)
```

## Installation (Python 3.12, environnement virtuel « env »)

```bash
python3.12 -m venv env
source env/bin/activate            # Windows : env\Scripts\activate
pip install -r requirements.txt    # Django 5.2.*

python manage.py makemigrations AccountApp AppointmentApp   # migrations déjà fournies
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Avec uv, `uv sync` puis `uv run python manage.py ...` donne le même résultat.

* Front-Office : http://127.0.0.1:8000/
* Admin : http://127.0.0.1:8000/admin/

### Données de test et permissions (raccourci des étapes III.5 et III.6)

```bash
python manage.py init_cabinet          # groupe « Secrétaires » + compte secretaire1
python manage.py init_cabinet --demo   # + 6 spécialités, 5 médecins, 5 patients, 10 rendez-vous
```

* Compte secrétaire : `secretaire1` / `Secretaire#2026` (« Statut équipe » coché, pas super-utilisateur). Le mot de passe se change avec `--password`.
* Groupe « Secrétaires » : view, add et change sur Appointment ; view sur Doctor, Patient et Specialty ; aucun delete.
* La commande peut être relancée sans créer de doublons. Ces étapes restent réalisables à la main depuis le Dashboard, ce qui est l'objectif pédagogique.

## Tests

```bash
python manage.py test        # 56 tests : modèles, admin, permissions, Front-Office, CRUD
```

## Correspondance avec l'énoncé

| Énoncé | Implémentation |
|---|---|
| I. `AUTH_USER_MODEL = 'AccountApp.User'` avant toute migration | `settings.py` |
| II.1 Doctor / Patient héritent de User (multi-tables, `user_ptr`) | `AccountApp/models.py` |
| `license_number` : max_length=6, unique, `MinLengthValidator(6)` | `Doctor` |
| `national_id`, `phone` : `RegexValidator(r'^\d{8}$')` | validateur partagé `eight_digits_validator` |
| `birth_date` < aujourd'hui | fonction `validate_past_date` (avec `timezone.localdate()`) |
| `prescription` : FileField facultatif, `upload_to='prescriptions/'`, PDF seulement | `FileExtensionValidator(['pdf'])` ; MEDIA_URL et MEDIA_ROOT dans settings |
| `status` : `Status(models.TextChoices)`, PENDING par défaut | `Appointment.Status` |
| `appointment_date` > maintenant (à la création ou si la date change) | `Appointment.clean()` ; un RDV passé reste modifiable |
| Unicité (médecin, date) et tri par date | `Meta.constraints = [UniqueConstraint(...)]`, `ordering` |
| II.2 Base nommée d'après la classe | `3A50.sqlite3` |
| III.1 `LANGUAGE_CODE = 'fr'` | `settings.py` |
| III.3 Specialty / Doctor / Patient : list_display, list_filter, search_fields, ordering | `AccountApp/admin.py` |
| III.3.4 `CustomUserAdmin(UserAdmin)` + `add_fieldsets` (prénom, nom, e-mail) | `AccountApp/admin.py` |
| III.3.5 `inlines = [AppointmentInline]` (StackedInline) dans PatientAdmin | déclaré dans `AppointmentApp/admin.py`, importé dans `AccountApp/admin.py` |
| III.3.6 fieldsets « Compte » + « Médecin » / « Patient », sans mot de passe | `DoctorAdmin`, `PatientAdmin` |
| III.4.1 `__str__()` lisible | `Sara Ben Ali → Dr Ahmed Ben Salah le 08/12/2026 09:00` |
| III.4.2–7 list_display, list_filter (+ `DateRangeFilter`), search_fields, ordering, readonly_fields, fieldsets | `AppointmentApp/admin.py` |
| III.4.8 Actions « Confirmer » / « Annuler » (`queryset.update()`) | `confirm_appointments`, `cancel_appointments` |
| III.6 Groupe « Secrétaires » et secretaire1 | `init_cabinet` ou manuellement |

| IV.1 `urls.py` par application, `include()`, routes nommées | `AccountApp/urls.py` (préfixe vide), `AppointmentApp/urls.py` (préfixe `rdv/`) |
| IV.2 `bonjour` avec `HttpResponse()` et `<str:classe>` | `/bonjour/3A50/` affiche « Bonjour 3A50 » |
| IV.3 `ListMedecin` (render + context, `{% for %}…{% empty %}`, `doctor.specialties.all`) | `/medecins/v1/` |
| IV.4 `DetailMedecin` avec `re_path(r'^medecin/(?P<doctor_id>[0-9]+)/$')` et `Http404` | `/medecin/<id>/` |
| IV.5 `ListPatient` et lien `{% url 'mes_rdv' patient.id %}` | `/patients/` |
| IV.6 `MesRdv` : `try/except Patient.DoesNotExist`, filtre `date`, `get_status_display` | `/rdv/<patient_id>/` |
| IV.7 `DetailRdv` : 404 si le RDV n'est pas à ce patient ; lien ordonnance ou « Aucune ordonnance » | `/rdv/<patient_id>/<rdv_id>/` |
| V.8 `ListMedecin` réécrite en `ListView` (template_name, context_object_name) | `/medecins/` (même gabarit) |
| V.9 `Appointment.get_absolute_url()` avec `reverse()`, utilisé pour le lien « Détails » | `models.py`, `mes_rdv.html` |
| V.10 `DetailRdv` réécrite en `DetailView` | `/rdv/detail/<pk>/` |
| V.11 `PrendreRdv` (`CreateView`, fields doctor/appointment_date/reason, `form_valid()`) | `/rdv/<patient_id>/nouveau/` |
| V.12 `UpdateRdv` (`UpdateView`, `queryset` filtré sur « En attente », statut non modifiable) | `/rdv/<patient_id>/<pk>/modifier/` |
| V.13 Bouton « Annuler » (POST + `{% csrf_token %}`, puis `disabled`) | `/rdv/<patient_id>/<pk>/annuler/` |
| V.14 `DeleteRdv` (`DeleteView`, page de confirmation, `success_url = reverse_lazy('list_patient')`) | `/rdv/<patient_id>/<pk>/supprimer/` |

Les versions de la partie IV restent accessibles à côté de leur réécriture de la partie V, ce qui permet de comparer les deux : `/medecins/v1/` pour la vue fonction ListMedecin, `/rdv/<patient_id>/<rdv_id>/` pour la vue fonction DetailRdv.

### « Pour aller plus loin » (implémenté)

* `get_readonly_fields()` : `license_number` et `national_id` deviennent non modifiables après la création.
* `autocomplete_fields = ('doctor', 'patient')`, possible grâce aux `search_fields` de DoctorAdmin et PatientAdmin.
* `filter_horizontal = ('specialties',)` et `list_per_page = 20`.
* Colonne calculée dans la liste des médecins : « Confirmé aujourd'hui », la durée totale des rendez-vous confirmés du jour. Elle est calculée par annotation `Sum`, sans requête par ligne, et la colonne est triable.

### Choix de conception

* **Mot de passe de Doctor / Patient** : il n'apparaît pas dans leurs fieldsets, car il serait enregistré en clair. Un compte créé depuis « Médecins » ou « Patients » reçoit un mot de passe *inutilisable*. La fiche affiche un lien « définir / modifier le mot de passe » qui ouvre le formulaire haché de UserAdmin. Ce lien n'est visible que par les utilisateurs qui ont la permission change_user.
* **Nom et prénom obligatoires** pour un médecin ou un patient dans l'admin. Dans `AbstractUser`, ces champs sont facultatifs.
* **Actions en masse** : `queryset.update()` n'appelle ni `save()` ni `clean()`. Elles fonctionnent donc sur un RDV passé. Le champ `updated_at` (auto_now) est renseigné explicitement, sinon il ne serait pas mis à jour. Les deux actions exigent la permission « change ».
* **Filtre « date du rendez-vous »** : « Aujourd'hui » et « Cette semaine » (du lundi au dimanche) se calculent sur des plages en heure locale (Africa/Tunis). « À venir » couvre `appointment_date >= now()`.
* La règle « date future » n'est **pas** un `CheckConstraint`, car une contrainte SQL ne peut pas dépendre de l'heure courante.

### Choix de conception — Front-Office (parties IV et V)

* **Patient dans l'URL** : comme le demande l'énoncé, il n'y a pas d'authentification côté Front-Office. Les vues de modification, d'annulation et de suppression vérifient tout de même que le rendez-vous appartient au patient de l'URL ; sinon elles renvoient 404.
* **UpdateRdv et créneau déjà pris** : `doctor` ne figure pas dans le formulaire, donc le ModelForm ignore la `UniqueConstraint (doctor, appointment_date)`. `form_valid()` appelle `validate_constraints()` : un créneau déjà pris affiche une erreur au lieu de provoquer une `IntegrityError`.
* **Message d'erreur du créneau** : la contrainte porte un `violation_error_message` en français (« Ce médecin a déjà un rendez-vous à cette date et heure. »). Il est ajouté par la migration `0002`.
* **Saisie de la date** : `appointment_date` utilise le sélecteur natif du navigateur (`<input type="datetime-local">`).
* **Messages** : chaque action (création, modification, annulation, suppression) affiche un message de confirmation (framework `messages`).
* **Annulation** : elle passe par `save(update_fields=['status', 'updated_at'])`, sans `clean()`, ce qui permet d'annuler aussi un rendez-vous passé. La vue n'accepte que POST : un GET renvoie 405.
* **Suppression** : `DeleteRdv` supprime aussi le PDF de l'ordonnance du disque.
* **Vue bonjour** : la valeur venant de l'URL est échappée (`escape()`) avant d'être insérée dans la réponse HTML.
