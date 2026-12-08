from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from AccountApp.models import Doctor, Patient, Specialty
from AppointmentApp.admin import _local_midnight
from AppointmentApp.models import Appointment


def make_doctor(username="dr1", license_number="123456", **extra):
    data = dict(username=username, password="x", first_name="Ali", last_name="Ben",
                license_number=license_number, phone="12345678")
    data.update(extra)
    return Doctor.objects.create_user(**data)


def make_patient(username="p1", national_id="01234567", **extra):
    data = dict(username=username, password="x", first_name="Sara", last_name="Trabelsi",
                national_id=national_id, phone="98765432",
                birth_date=timezone.localdate() - timedelta(days=9000))
    data.update(extra)
    return Patient.objects.create_user(**data)


class AccountModelsTests(TestCase):
    def setUp(self):
        self.cardio = Specialty.objects.create(name="Cardiologie")
        self.doctor = make_doctor()
        self.doctor.specialties.add(self.cardio)
        self.patient = make_patient()

    def test_custom_user_model(self):
        self.assertEqual(settings.AUTH_USER_MODEL, "AccountApp.User")
        self.assertEqual(get_user_model()._meta.label, "AccountApp.User")

    def test_multi_table_inheritance(self):
        User = get_user_model()
        self.assertTrue(User.objects.filter(pk=self.patient.pk).exists())
        self.assertEqual(self.patient.pk, self.patient.user_ptr_id)
        self.assertEqual(self.doctor.pk, self.doctor.user_ptr_id)
        self.assertTrue(self.doctor.check_password("x"))

    def test_license_number_length(self):
        self.doctor.license_number = "123"
        with self.assertRaises(ValidationError) as ctx:
            self.doctor.full_clean()
        self.assertIn("license_number", ctx.exception.message_dict)

    def test_unique_business_ids(self):
        other = Doctor(username="dr2", license_number="123456", phone="11111111")
        other.set_unusable_password()
        with self.assertRaises(ValidationError) as ctx:
            other.full_clean()
        self.assertIn("license_number", ctx.exception.message_dict)

    def test_national_id_and_phone(self):
        self.patient.national_id = "12AB5678"
        self.patient.phone = "123"
        with self.assertRaises(ValidationError) as ctx:
            self.patient.full_clean()
        self.assertIn("national_id", ctx.exception.message_dict)
        self.assertIn("phone", ctx.exception.message_dict)

    def test_birth_date_in_past(self):
        self.patient.birth_date = timezone.localdate()
        with self.assertRaises(ValidationError) as ctx:
            self.patient.full_clean()
        self.assertEqual(len(ctx.exception.message_dict["birth_date"]), 1)  # un seul message

    def test_specialties_many_to_many(self):
        self.assertEqual(list(self.cardio.doctors.all()), [self.doctor])


class AccountAdminTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser("admin", "admin@x.tn", "pass")
        self.client.force_login(self.admin)
        self.cardio = Specialty.objects.create(name="Cardiologie")
        self.doctor = make_doctor()
        self.doctor.specialties.add(self.cardio)
        self.patient = make_patient()

    def test_pages_load(self):
        for name, args in [
            ("admin:index", []),
            ("admin:AccountApp_specialty_changelist", []),
            ("admin:AccountApp_specialty_add", []),
            ("admin:AccountApp_doctor_changelist", []),
            ("admin:AccountApp_doctor_add", []),
            ("admin:AccountApp_doctor_change", [self.doctor.pk]),
            ("admin:AccountApp_patient_changelist", []),
            ("admin:AccountApp_patient_add", []),
            ("admin:AccountApp_patient_change", [self.patient.pk]),
            ("admin:AccountApp_user_changelist", []),
            ("admin:AccountApp_user_add", []),
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200)

    def test_user_add_form_has_names_and_hashes_password(self):
        url = reverse("admin:AccountApp_user_add")
        form = self.client.get(url).context["adminform"].form
        for field in ("first_name", "last_name", "email", "password1", "password2"):
            self.assertIn(field, form.fields)
        self.client.post(url, {
            "username": "nadia", "usable_password": "true",
            "password1": "Un-Mot2Passe!", "password2": "Un-Mot2Passe!",
            "first_name": "Nadia", "last_name": "Ayari", "email": "n@x.tn",
        })
        user = get_user_model().objects.get(username="nadia")
        self.assertEqual((user.first_name, user.last_name), ("Nadia", "Ayari"))
        self.assertNotEqual(user.password, "Un-Mot2Passe!")
        self.assertTrue(user.check_password("Un-Mot2Passe!"))

    def test_doctor_add_via_admin(self):
        response = self.client.post(reverse("admin:AccountApp_doctor_add"), {
            "username": "dr.new", "first_name": "Mehdi", "last_name": "Gharbi", "email": "",
            "license_number": "654321", "phone": "71234567", "specialties": [self.cardio.pk],
        })
        self.assertEqual(response.status_code, 302)
        doctor = Doctor.objects.get(username="dr.new")
        self.assertFalse(doctor.has_usable_password())  # jamais de mot de passe en clair
        self.assertEqual(list(doctor.specialties.all()), [self.cardio])

    def test_doctor_add_form_rejects_invalid_values(self):
        response = self.client.post(reverse("admin:AccountApp_doctor_add"), {
            "username": "dr.bad", "first_name": "", "last_name": "X",
            "license_number": "12", "phone": "12ab",
        })
        self.assertEqual(response.status_code, 200)
        errors = response.context["adminform"].form.errors
        for field in ("first_name", "license_number", "phone"):
            self.assertIn(field, errors)

    def test_patient_birth_date_validator_in_admin(self):
        response = self.client.post(reverse("admin:AccountApp_patient_add"), {
            "username": "p.futur", "first_name": "A", "last_name": "B",
            "national_id": "11112222", "phone": "22223333",
            "birth_date": (timezone.localdate() + timedelta(days=1)).isoformat(),
            "appointments-TOTAL_FORMS": "0", "appointments-INITIAL_FORMS": "0",
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("birth_date", response.context["adminform"].form.errors)

    def test_business_ids_readonly_after_creation(self):
        doctor_admin = self.client.get(reverse("admin:AccountApp_doctor_change", args=[self.doctor.pk]))
        self.assertNotIn("license_number", doctor_admin.context["adminform"].form.fields)
        patient_admin = self.client.get(reverse("admin:AccountApp_patient_change", args=[self.patient.pk]))
        self.assertNotIn("national_id", patient_admin.context["adminform"].form.fields)
        add_form = self.client.get(reverse("admin:AccountApp_patient_add")).context["adminform"].form
        self.assertIn("national_id", add_form.fields)

    def test_fieldsets_sections(self):
        response = self.client.get(reverse("admin:AccountApp_doctor_change", args=[self.doctor.pk]))
        titles = [fs.name for fs in response.context["adminform"]]
        self.assertEqual(titles, ["Compte", "Médecin"])
        self.assertContains(response, reverse("admin:auth_user_password_change", args=[self.doctor.pk]))
        self.assertNotIn("password", response.context["adminform"].form.fields)

    def test_patient_inline_shows_appointments(self):
        Appointment.objects.create(doctor=self.doctor, patient=self.patient, reason="Suivi tension",
                                   appointment_date=timezone.now() + timedelta(days=2))
        response = self.client.get(reverse("admin:AccountApp_patient_change", args=[self.patient.pk]))
        self.assertEqual(len(response.context["inline_admin_formsets"]), 1)
        self.assertContains(response, "Suivi tension")

    def test_confirmed_minutes_today_column(self):
        start = _local_midnight(timezone.localdate())
        for hour, status, minutes in [(9, "CONFIRMED", 30), (10, "CONFIRMED", 45), (11, "PENDING", 60)]:
            Appointment.objects.create(doctor=self.doctor, patient=self.patient, reason="r",
                                       status=status, duration_minutes=minutes,
                                       appointment_date=start + timedelta(hours=hour))
        Appointment.objects.create(doctor=self.doctor, patient=self.patient, reason="r",
                                   status="CONFIRMED", duration_minutes=99,
                                   appointment_date=start + timedelta(days=1, hours=9))
        response = self.client.get(reverse("admin:AccountApp_doctor_changelist"))
        self.assertEqual(response.context["cl"].result_list[0]._confirmed_today, 75)
        self.assertContains(response, "75 min")

    def test_doctor_filter_by_specialty(self):
        make_doctor(username="dr2", license_number="222222")
        url = reverse("admin:AccountApp_doctor_changelist") + f"?specialties__id__exact={self.cardio.pk}"
        self.assertEqual(list(self.client.get(url).context["cl"].result_list), [self.doctor])


class SecretaryPermissionsTests(TestCase):
    def setUp(self):
        call_command("init_cabinet", "--demo", stdout=open("/dev/null", "w"))
        self.client.login(username="secretaire1", password="Secretaire#2026")

    def test_secretary_account(self):
        user = get_user_model().objects.get(username="secretaire1")
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.groups.filter(name="Secrétaires").exists())

    def test_demo_data_volume(self):
        self.assertGreaterEqual(Specialty.objects.count(), 5)
        self.assertEqual(Doctor.objects.count(), 5)
        self.assertEqual(Patient.objects.count(), 5)
        self.assertEqual(Appointment.objects.count(), 10)

    def test_allowed_and_forbidden_pages(self):
        doctor = Doctor.objects.first()
        appointment = Appointment.objects.first()
        allowed = [
            reverse("admin:AppointmentApp_appointment_changelist"),
            reverse("admin:AppointmentApp_appointment_add"),
            reverse("admin:AppointmentApp_appointment_change", args=[appointment.pk]),
            reverse("admin:AccountApp_doctor_changelist"),
            reverse("admin:AccountApp_doctor_change", args=[doctor.pk]),  # lecture seule
            reverse("admin:AccountApp_patient_changelist"),
            reverse("admin:AccountApp_specialty_changelist"),
        ]
        forbidden = [
            reverse("admin:AppointmentApp_appointment_delete", args=[appointment.pk]),
            reverse("admin:AccountApp_doctor_add"),
            reverse("admin:AccountApp_patient_add"),
            reverse("admin:AccountApp_specialty_add"),
            reverse("admin:AccountApp_user_changelist"),
        ]
        for url in allowed:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        for url in forbidden:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_actions_offered_to_secretary(self):
        response = self.client.get(reverse("admin:AppointmentApp_appointment_changelist"))
        actions = [name for name, _ in response.context["action_form"].fields["action"].choices]
        self.assertIn("confirm_appointments", actions)
        self.assertIn("cancel_appointments", actions)
        self.assertNotIn("delete_selected", actions)

    def test_doctor_page_is_read_only_without_password_link(self):
        doctor = Doctor.objects.first()
        response = self.client.get(reverse("admin:AccountApp_doctor_change", args=[doctor.pk]))
        self.assertFalse(response.context["has_change_permission"])
        self.assertNotContains(response, "/password/")


# ---------------------------------------------------------------------------
# Partie IV / V — Front-Office (AccountApp)
# ---------------------------------------------------------------------------
class FrontOfficeAccountTests(TestCase):
    def setUp(self):
        self.cardio = Specialty.objects.create(name="Cardiologie")
        self.doctor = make_doctor()
        self.doctor.specialties.add(self.cardio)
        self.other = make_doctor(username="dr2", license_number="222222", first_name="Zied", last_name="Amri")
        self.patient = make_patient()

    def test_named_routes(self):
        self.assertEqual(reverse("bonjour", args=["3A50"]), "/bonjour/3A50/")
        self.assertEqual(reverse("list_medecin"), "/medecins/")
        self.assertEqual(reverse("detail_medecin", args=[5]), "/medecin/5/")
        self.assertEqual(reverse("list_patient"), "/patients/")
        self.assertEqual(reverse("mes_rdv", args=[5]), "/rdv/5/")

    def test_bonjour(self):
        response = self.client.get("/bonjour/3A50/")
        self.assertEqual(response.content.decode(), "Bonjour 3A50")
        response = self.client.get(reverse("bonjour", args=["<img src=x>"]))
        self.assertEqual(response.content.decode(), "Bonjour &lt;img src=x&gt;")

    def test_list_medecin_function_and_listview(self):
        from AccountApp.views import ListMedecinView
        for name in ("list_medecin_fonction", "list_medecin"):
            with self.subTest(route=name):
                response = self.client.get(reverse(name))
                self.assertTemplateUsed(response, "AccountApp/list_medecin.html")
                self.assertEqual(len(response.context["medecins"]), 2)
                self.assertContains(response, "Dr Ali Ben")
                self.assertContains(response, "Cardiologie")
                self.assertContains(response, "Aucune spécialité")  # {% empty %}
                self.assertContains(response, reverse("detail_medecin", args=[self.doctor.pk]))
        self.assertIs(self.client.get(reverse("list_medecin")).resolver_match.func.view_class, ListMedecinView)

    def test_list_medecin_empty(self):
        Doctor.objects.all().delete()
        self.assertContains(self.client.get(reverse("list_medecin")), "Aucun médecin enregistré.")

    def test_detail_medecin(self):
        Appointment.objects.create(doctor=self.doctor, patient=self.patient, reason="Suivi",
                                   appointment_date=timezone.now() + timedelta(days=1))
        response = self.client.get(reverse("detail_medecin", args=[self.doctor.pk]))
        self.assertContains(response, "123456")
        self.assertContains(response, "Cardiologie")
        self.assertContains(response, "Sara Trabelsi")
        self.assertEqual(self.client.get("/medecin/99999/").status_code, 404)   # Http404
        self.assertEqual(self.client.get("/medecin/abc/").status_code, 404)     # regex [0-9]+

    def test_list_patient_links(self):
        response = self.client.get(reverse("list_patient"))
        self.assertContains(response, "Mes rendez-vous")
        self.assertContains(response, f'href="{reverse("mes_rdv", args=[self.patient.id])}"')
