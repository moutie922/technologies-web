import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from AccountApp.models import Doctor, Patient
from AppointmentApp.admin import _local_midnight
from AppointmentApp.models import Appointment
from AppointmentApp.views import DetailRdvView


class AppointmentTestMixin:
    def setUp(self):
        self.doctor = Doctor.objects.create_user(
            username="dr1", password="x", first_name="Ali", last_name="Ben",
            license_number="123456", phone="12345678")
        self.patient = Patient.objects.create_user(
            username="p1", password="x", first_name="Sara", last_name="Trabelsi",
            national_id="01234567", phone="98765432",
            birth_date=timezone.localdate() - timedelta(days=9000))

    def appt(self, when, **extra):
        data = dict(doctor=self.doctor, patient=self.patient, reason="Contrôle", appointment_date=when)
        data.update(extra)
        return Appointment(**data)


class AppointmentModelTests(AppointmentTestMixin, TestCase):
    def test_defaults_and_future_date(self):
        a = self.appt(timezone.now() + timedelta(days=1))
        a.full_clean()
        a.save()
        self.assertEqual(a.status, Appointment.Status.PENDING)
        self.assertEqual(a.duration_minutes, 30)
        self.assertFalse(a.prescription)
        with self.assertRaises(ValidationError) as ctx:
            self.appt(timezone.now() - timedelta(hours=1)).full_clean()
        self.assertIn("appointment_date", ctx.exception.message_dict)

    def test_past_appointment_still_editable(self):
        a = self.appt(timezone.now() - timedelta(days=2))
        a.save()  # save() n'appelle pas clean()
        a.status = Appointment.Status.CONFIRMED
        a.prescription = SimpleUploadedFile("ord.pdf", b"%PDF-1.4")
        a.full_clean()  # date inchangée -> pas d'erreur

    def test_changing_date_to_past_is_rejected(self):
        a = self.appt(timezone.now() + timedelta(days=2))
        a.save()
        a.appointment_date = timezone.now() - timedelta(days=1)
        with self.assertRaises(ValidationError):
            a.full_clean()

    def test_prescription_pdf_only(self):
        a = self.appt(timezone.now() + timedelta(days=1))
        a.prescription = SimpleUploadedFile("ord.txt", b"x")
        with self.assertRaises(ValidationError) as ctx:
            a.full_clean()
        self.assertIn("prescription", ctx.exception.message_dict)

    def test_unique_doctor_date(self):
        d = timezone.now() + timedelta(days=3)
        self.appt(d).save()
        with self.assertRaises(ValidationError):  # côté formulaire / full_clean()
            self.appt(d, reason="b").full_clean()
        with self.assertRaises(IntegrityError):  # côté base de données
            Appointment.objects.create(doctor=self.doctor, patient=self.patient, reason="b", appointment_date=d)

    def test_str_is_readable(self):
        a = self.appt(timezone.now() + timedelta(days=1))
        self.assertIn("Sara Trabelsi → Dr Ali Ben le ", str(a))

    def test_ordering(self):
        late = self.appt(timezone.now() + timedelta(days=5))
        late.save()
        early = self.appt(timezone.now() + timedelta(days=1))
        early.save()
        self.assertEqual(list(Appointment.objects.all()), [early, late])


class AppointmentAdminTests(AppointmentTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        admin = get_user_model().objects.create_superuser("admin", "admin@x.tn", "pass")
        self.client.force_login(admin)
        self.changelist = reverse("admin:AppointmentApp_appointment_changelist")
        start = _local_midnight(timezone.localdate())
        self.today = self.appt(start + timedelta(hours=12))
        self.past = self.appt(start - timedelta(days=8), status="CONFIRMED")
        self.soon = self.appt(timezone.now() + timedelta(days=1))
        self.later = self.appt(start + timedelta(days=8, hours=10))
        for a in (self.today, self.past, self.soon, self.later):
            a.save()

    def results(self, query=""):
        response = self.client.get(self.changelist + query)
        self.assertEqual(response.status_code, 200)
        return set(response.context["cl"].queryset)

    def test_pages_load(self):
        self.assertEqual(self.client.get(reverse("admin:AppointmentApp_appointment_add")).status_code, 200)
        response = self.client.get(reverse("admin:AppointmentApp_appointment_change", args=[self.past.pk]))
        self.assertEqual(response.status_code, 200)
        titles = [fs.name for fs in response.context["adminform"]]
        self.assertEqual(titles, ["Participants", "Planification", "Dossier", "Suivi"])

    def test_list_ordering_most_recent_first(self):
        response = self.client.get(self.changelist)
        dates = [a.appointment_date for a in response.context["cl"].result_list]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_date_range_filter(self):
        self.assertEqual(self.results("?periode=today"), {self.today})
        week = self.results("?periode=week")
        self.assertIn(self.today, week)
        self.assertNotIn(self.past, week)
        self.assertNotIn(self.later, week)
        self.assertEqual(self.results("?periode=upcoming") - {self.today}, {self.soon, self.later})
        self.assertEqual(len(self.results()), 4)

    def test_status_and_doctor_filters(self):
        self.assertEqual(self.results("?status__exact=CONFIRMED"), {self.past})
        self.assertEqual(len(self.results(f"?doctor__id__exact={self.doctor.pk}")), 4)

    def test_search_on_related_fields(self):
        for term in ("Trabelsi", "01234567", "Ben", "123456"):
            with self.subTest(term=term):
                self.assertEqual(len(self.results(f"?q={term}")), 4)
        self.assertEqual(self.results("?q=inconnu"), set())

    def test_bulk_actions_on_past_appointment(self):
        before = Appointment.objects.get(pk=self.past.pk).updated_at
        self.client.post(self.changelist, {
            "action": "cancel_appointments", "_selected_action": [self.past.pk, self.soon.pk]})
        self.past.refresh_from_db()
        self.soon.refresh_from_db()
        self.assertEqual(self.past.status, Appointment.Status.CANCELLED)
        self.assertEqual(self.soon.status, Appointment.Status.CANCELLED)
        self.assertGreater(self.past.updated_at, before)
        self.client.post(self.changelist, {
            "action": "confirm_appointments", "_selected_action": [self.past.pk]})
        self.past.refresh_from_db()
        self.assertEqual(self.past.status, Appointment.Status.CONFIRMED)

    def test_add_form_rejects_past_date_and_duplicate_slot(self):
        url = reverse("admin:AppointmentApp_appointment_add")
        base = {"doctor": self.doctor.pk, "patient": self.patient.pk, "reason": "Bilan",
                "duration_minutes": 30, "status": "PENDING"}
        past = timezone.localtime(timezone.now() - timedelta(days=1))
        response = self.client.post(url, {**base, "appointment_date_0": past.strftime("%d/%m/%Y"),
                                          "appointment_date_1": "10:00:00"})
        self.assertIn("appointment_date", response.context["adminform"].form.errors)

        taken = timezone.localtime(self.later.appointment_date)
        response = self.client.post(url, {**base, "appointment_date_0": taken.strftime("%d/%m/%Y"),
                                          "appointment_date_1": taken.strftime("%H:%M:%S")})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["adminform"].form.non_field_errors())

        free = taken + timedelta(hours=1)
        response = self.client.post(url, {**base, "appointment_date_0": free.strftime("%d/%m/%Y"),
                                          "appointment_date_1": free.strftime("%H:%M:%S")})
        self.assertEqual(response.status_code, 302)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_edit_past_appointment_in_admin(self):
        url = reverse("admin:AppointmentApp_appointment_change", args=[self.past.pk])
        local = timezone.localtime(self.past.appointment_date)
        response = self.client.post(url, {
            "doctor": self.doctor.pk, "patient": self.patient.pk, "reason": "Contrôle",
            "appointment_date_0": local.strftime("%d/%m/%Y"),
            "appointment_date_1": local.strftime("%H:%M:%S"),
            "duration_minutes": 30, "status": "CONFIRMED",
            "prescription": SimpleUploadedFile("ordonnance.pdf", b"%PDF-1.4", content_type="application/pdf"),
        })
        self.assertEqual(response.status_code, 302)
        self.past.refresh_from_db()
        self.assertTrue(self.past.prescription.name.startswith("prescriptions/"))


# ---------------------------------------------------------------------------
# Parties IV et V — Front-Office (rendez-vous d'un patient)
# ---------------------------------------------------------------------------
@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class FrontOfficeRdvTests(AppointmentTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.other_patient = Patient.objects.create_user(
            username="p2", password="x", first_name="Omar", last_name="Chaabane",
            national_id="11111111", phone="22222222", birth_date=timezone.localdate() - timedelta(days=12000))
        now = timezone.now().replace(second=0, microsecond=0)
        self.pending = self.appt(now + timedelta(days=2))
        self.confirmed = self.appt(now + timedelta(days=4), status="CONFIRMED")
        self.cancelled = self.appt(now + timedelta(days=6), status="CANCELLED")
        self.foreign = self.appt(now + timedelta(days=3), patient=self.other_patient, reason="Autre patient")
        for a in (self.cancelled, self.pending, self.confirmed, self.foreign):
            a.save()
        self.mes_rdv = reverse("mes_rdv", args=[self.patient.pk])

    def local(self, dt):
        return timezone.localtime(dt).strftime("%Y-%m-%dT%H:%M")

    # --- IV.6 MesRdv -------------------------------------------------------
    def test_mes_rdv_sorted_and_formatted(self):
        response = self.client.get(self.mes_rdv)
        rdvs = list(response.context["rendez_vous"])
        self.assertEqual(rdvs, [self.pending, self.confirmed, self.cancelled])  # tri par date
        self.assertNotIn(self.foreign, rdvs)
        self.assertContains(response, timezone.localtime(self.pending.appointment_date).strftime("%d/%m/%Y %H:%M"))
        for label in ("En attente", "Confirmé", "Annulé"):
            self.assertContains(response, label)  # get_status_display
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_mes_rdv_unknown_patient(self):
        self.assertEqual(self.client.get(reverse("mes_rdv", args=[99999])).status_code, 404)

    # --- IV.7 DetailRdv (vue fonction) ------------------------------------
    def test_detail_rdv_function(self):
        url = reverse("detail_rdv_patient", args=[self.patient.pk, self.pending.pk])
        response = self.client.get(url)
        self.assertContains(response, "Aucune ordonnance")
        # rendez-vous d'un autre patient, ou inexistant -> 404
        self.assertEqual(self.client.get(reverse("detail_rdv_patient", args=[self.patient.pk, self.foreign.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("detail_rdv_patient", args=[self.patient.pk, 99999])).status_code, 404)

    def test_detail_rdv_prescription_link(self):
        self.confirmed.prescription = SimpleUploadedFile("ordonnance.pdf", b"%PDF-1.4")
        self.confirmed.save()
        response = self.client.get(reverse("detail_rdv_patient", args=[self.patient.pk, self.confirmed.pk]))
        self.assertContains(response, self.confirmed.prescription.url)
        self.assertNotContains(response, "Aucune ordonnance")

    # --- V.9 / V.10 get_absolute_url + DetailView -------------------------
    def test_get_absolute_url_and_detail_view(self):
        url = self.pending.get_absolute_url()
        self.assertEqual(url, f"/rdv/detail/{self.pending.pk}/")
        response = self.client.get(url)
        self.assertIs(response.resolver_match.func.view_class, DetailRdvView)
        self.assertTemplateUsed(response, "AppointmentApp/detail_rdv.html")
        self.assertEqual(response.context["rdv"], self.pending)
        self.assertContains(self.client.get(self.mes_rdv), f'href="{url}"')  # lien « Détails »
        self.assertEqual(self.client.get("/rdv/detail/99999/").status_code, 404)

    # --- V.11 PrendreRdv (CreateView) --------------------------------------
    def test_prendre_rdv(self):
        url = reverse("prendre_rdv", args=[self.patient.pk])
        form = self.client.get(url).context["form"]
        self.assertEqual(list(form.fields), ["doctor", "appointment_date", "reason"])
        when = timezone.localtime(timezone.now() + timedelta(days=9)).replace(second=0, microsecond=0)
        response = self.client.post(url, {
            "doctor": self.doctor.pk, "appointment_date": when.strftime("%Y-%m-%dT%H:%M"), "reason": "Bilan annuel",
            # champs absents du formulaire : ignorés
            "patient": self.other_patient.pk, "status": "CONFIRMED",
        })
        rdv = Appointment.objects.get(reason="Bilan annuel")
        self.assertEqual(rdv.patient, self.patient)                    # patient de l'URL
        self.assertEqual(rdv.status, Appointment.Status.PENDING)      # « En attente »
        self.assertEqual(rdv.appointment_date, when)
        self.assertRedirects(response, rdv.get_absolute_url())        # get_absolute_url()

    def test_prendre_rdv_validation(self):
        url = reverse("prendre_rdv", args=[self.patient.pk])
        past = self.client.post(url, {"doctor": self.doctor.pk, "reason": "x",
                                      "appointment_date": self.local(timezone.now() - timedelta(hours=2))})
        self.assertIn("appointment_date", past.context["form"].errors)     # clean() du modèle
        taken = self.client.post(url, {"doctor": self.doctor.pk, "reason": "x",
                                       "appointment_date": self.local(self.confirmed.appointment_date)})
        self.assertContains(taken, "Ce médecin a déjà un rendez-vous à cette date et heure.")
        self.assertEqual(self.client.get(reverse("prendre_rdv", args=[99999])).status_code, 404)

    # --- V.12 UpdateRdv (UpdateView) ---------------------------------------
    def test_update_rdv(self):
        url = reverse("update_rdv", args=[self.patient.pk, self.pending.pk])
        self.assertEqual(list(self.client.get(url).context["form"].fields), ["appointment_date", "reason"])
        new_date = timezone.localtime(timezone.now() + timedelta(days=10)).replace(second=0, microsecond=0)
        response = self.client.post(url, {"appointment_date": new_date.strftime("%Y-%m-%dT%H:%M"),
                                          "reason": "Motif modifié", "status": "CONFIRMED"})
        self.assertRedirects(response, self.pending.get_absolute_url())
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.reason, "Motif modifié")
        self.assertEqual(self.pending.appointment_date, new_date)
        self.assertEqual(self.pending.status, Appointment.Status.PENDING)  # statut non modifiable

    def test_update_only_pending_and_own(self):
        for rdv, patient in [(self.confirmed, self.patient), (self.cancelled, self.patient),
                             (self.foreign, self.patient)]:
            with self.subTest(rdv=rdv.reason, status=rdv.status):
                self.assertEqual(self.client.get(reverse("update_rdv", args=[patient.pk, rdv.pk])).status_code, 404)
        page = self.client.get(self.mes_rdv)
        self.assertContains(page, reverse("update_rdv", args=[self.patient.pk, self.pending.pk]))
        self.assertNotContains(page, reverse("update_rdv", args=[self.patient.pk, self.confirmed.pk]))

    def test_update_to_taken_slot_shows_error(self):
        url = reverse("update_rdv", args=[self.patient.pk, self.pending.pk])
        response = self.client.post(url, {"appointment_date": self.local(self.confirmed.appointment_date),
                                          "reason": "x"})
        self.assertEqual(response.status_code, 200)  # pas d'IntegrityError
        self.assertContains(response, "Ce médecin a déjà un rendez-vous à cette date et heure.")

    # --- V.13 Annuler (POST) ----------------------------------------------
    def test_annuler_rdv(self):
        url = reverse("annuler_rdv", args=[self.patient.pk, self.pending.pk])
        self.assertEqual(self.client.get(url).status_code, 405)  # POST uniquement
        self.assertContains(self.client.get(self.mes_rdv), " disabled>Annuler</button>", count=1)
        response = self.client.post(url)
        self.assertRedirects(response, self.mes_rdv)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Appointment.Status.CANCELLED)
        self.assertContains(self.client.get(self.mes_rdv), " disabled>Annuler</button>", count=2)
        foreign = reverse("annuler_rdv", args=[self.patient.pk, self.foreign.pk])
        self.assertEqual(self.client.post(foreign).status_code, 404)

    def test_annuler_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("annuler_rdv", args=[self.patient.pk, self.pending.pk]))
        self.assertEqual(response.status_code, 403)

    # --- V.14 DeleteRdv (DeleteView) ---------------------------------------
    def test_delete_rdv(self):
        url = reverse("delete_rdv", args=[self.patient.pk, self.confirmed.pk])
        response = self.client.get(url)
        self.assertTemplateUsed(response, "AppointmentApp/rdv_confirm_delete.html")
        self.assertTrue(Appointment.objects.filter(pk=self.confirmed.pk).exists())  # GET ne supprime rien
        response = self.client.post(url)
        self.assertRedirects(response, reverse("list_patient"))  # success_url = reverse_lazy(...)
        self.assertFalse(Appointment.objects.filter(pk=self.confirmed.pk).exists())
        foreign = reverse("delete_rdv", args=[self.patient.pk, self.foreign.pk])
        self.assertEqual(self.client.post(foreign).status_code, 404)
