from rest_framework.test import APITestCase
from unittest.mock import patch

from accounts.models import User
from mechanics.models import Mechanic, MechanicApplication
from vehicles.models import Vehicle

from .models import Job, JobReview


class MechanicAssignedJobsTests(APITestCase):
	def setUp(self):
		self.mechanic_user = User.objects.create_user(
			username="mechanic_one", password="test-password", role="Mechanic"
		)
		self.other_mechanic_user = User.objects.create_user(
			username="mechanic_two", password="test-password", role="Mechanic"
		)
		self.customer = User.objects.create_user(
			username="customer", password="test-password"
		)
		self.mechanic = self.create_mechanic(self.mechanic_user)
		other_mechanic = self.create_mechanic(self.other_mechanic_user)
		vehicle = Vehicle.objects.create(
			owner=self.customer,
			make="Test",
			model="Vehicle",
			year=2024,
		)

		self.assigned_job = Job.objects.create(
			customer=self.customer,
			mechanic=self.mechanic,
			vehicle=vehicle,
			latitude=0,
			longitude=0,
			status=Job.Status.ASSIGNED,
		)
		Job.objects.create(
			customer=self.customer,
			mechanic=other_mechanic,
			vehicle=vehicle,
			latitude=0,
			longitude=0,
			status=Job.Status.ASSIGNED,
		)
		self.completed_job = Job.objects.create(
			customer=self.customer,
			mechanic=self.mechanic,
			vehicle=vehicle,
			latitude=0,
			longitude=0,
			status=Job.Status.COMPLETED,
		)
		Job.objects.create(
			customer=self.customer,
			mechanic=other_mechanic,
			vehicle=vehicle,
			latitude=0,
			longitude=0,
			status=Job.Status.COMPLETED,
		)
		self.client.force_authenticate(user=self.mechanic_user)

	@staticmethod
	def create_mechanic(user):
		application = MechanicApplication.objects.create(
			applicant=user,
			status=MechanicApplication.Status.APPROVED,
			full_legal_name=user.username,
			id_document="id.pdf",
			years_experience=2,
			insurance_document="insurance.pdf",
			service_area="Central",
			background_check_consent=True,
		)
		return Mechanic.objects.create(user=user, application=application)

	def test_returns_only_this_mechanics_active_jobs(self):
		response = self.client.get("/jobs/my-assigned/")

		self.assertEqual(response.status_code, 200)
		self.assertEqual([job["id"] for job in response.data], [str(self.assigned_job.id)])

	def test_completed_history_includes_client_rating_and_comment(self):
		JobReview.objects.create(
			job=self.completed_job,
			customer=self.customer,
			mechanic=self.mechanic,
			rating=4,
			comment="Clear communication and careful work.",
		)

		response = self.client.get("/jobs/my-completed/")

		self.assertEqual(response.status_code, 200)
		self.assertEqual([job["id"] for job in response.data], [str(self.completed_job.id)])
		self.assertEqual(response.data[0]["review"]["rating"], 4)
		self.assertEqual(response.data[0]["review"]["comment"], "Clear communication and careful work.")

	@patch("jobs.views.send_push_notification.delay")
	def test_mechanic_advances_job_and_submits_completion_report(self, send_notification):
		# 1. Mechanic marks en route
		response = self.client.post(
			f"/jobs/{self.assigned_job.id}/mechanic-update/",
			{"status": "en_route"},
			format="json",
		)
		self.assertEqual(response.status_code, 200)

		# 2. Mechanic marks arrived / diagnosing and submits diagnosis findings
		response = self.client.post(
			f"/jobs/{self.assigned_job.id}/diagnose/",
			{
				"diagnosis_notes": "Tested alternator and battery; battery cell dead.",
				"spares_needed": [{"name": "12V Battery", "quantity": 1, "unit_cost": "0.00"}],
			},
			format="json",
		)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data["status"], "diagnosing")

		# 3. Simulate quotation accepted and paid
		self.assigned_job.status = "paid"
		self.assigned_job.save(update_fields=["status"])

		# 4. Mechanic starts work
		response = self.client.post(
			f"/jobs/{self.assigned_job.id}/mechanic-update/",
			{"status": "in_progress"},
			format="json",
		)
		self.assertEqual(response.status_code, 200)

		# 5. Mechanic completes job
		response = self.client.post(
			f"/jobs/{self.assigned_job.id}/mechanic-update/",
			{
				"status": "completed",
				"mechanic_notes": "Replaced the battery and tested the charging system.",
				"spares_bought": [
					{"name": "Battery", "quantity": 1, "unit_cost": "85.50"}
				],
			},
			format="json",
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data["status"], "completed")
		self.assertEqual(response.data["mechanic_notes"], "Replaced the battery and tested the charging system.")
		self.assertEqual(response.data["spares_bought"][0]["name"], "Battery")
		self.assigned_job.refresh_from_db()
		self.assertEqual(self.assigned_job.spares_bought[0]["unit_cost"], "85.50")

	def test_mechanic_cannot_update_another_mechanics_job(self):
		self.client.force_authenticate(user=self.other_mechanic_user)
		response = self.client.post(
			f"/jobs/{self.assigned_job.id}/mechanic-update/",
			{"status": "en_route"},
			format="json",
		)

		self.assertEqual(response.status_code, 404)
