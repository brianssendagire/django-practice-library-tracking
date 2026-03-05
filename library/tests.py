from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.db import transaction, connection

from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from library.tasks import send_loan_notification
from library.models import Loan, Member, Author, Book


class TaskTests(TransactionTestCase):  # Use TransactionTestCase, TestCase wraps each test in a database transaction

    def setUp(self):
        # TransactionTestCase doesn't reset IDs, so we create fresh data
        self.user = User.objects.create(username="testuser")
        self.member = Member.objects.create(user=self.user)
        self.author = Author.objects.create(first_name="Test", last_name="Author")
        self.book = Book.objects.create(title="Test Book", author=self.author, isbn="123")
        self.loan = Loan.objects.create(book=self.book, member=self.member)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    @patch('library.loan_service.send_mail')  # docker compose exec web python manage.py test library.tests.TaskTests
    def test_send_loan_notification_idempotency(self, mock_mail):
        # Or docker compose exec web python manage.py test library.tests.TaskTests.test_send_loan_notification_idempotency -v 2

        # 1. Run task first time
        # This will now trigger the on_commit hook properly
        send_loan_notification(self.loan.id)

        self.loan.refresh_from_db()
        self.assertTrue(self.loan.application_notified)
        self.assertEqual(mock_mail.call_count, 1)

        # 2. Run task second time (The Idempotency Test)
        send_loan_notification(self.loan.id)

        # application_notified check in services.py should prevent 2nd email
        self.assertEqual(mock_mail.call_count, 1)


class LoanIntegrationTests(APITestCase):

    def setUp(self):
        self.user = User.objects.create(username="testuser")
        self.member = Member.objects.create(user=self.user)
        self.author = Author.objects.create(first_name="Test", last_name="Author")
        self.book = Book.objects.create(title="Test Book", author=self.author, isbn="123")
        self.loan_url = f"/api/books/{self.book.id}/loan/"

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_loan_workflow(self):
        response = self.client.post(self.loan_url, {'member_id': self.member.id})

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data.get('status'), "Book loaned successfully.")

        loan = Loan.objects.get(book=self.book, member=self.member)
        self.assertTrue(loan is not None)
        self.assertTrue(loan.application_notified)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_due_date_extension_workflow(self):
        additional_days = 3
        loan = Loan.objects.create(book=self.book, member=self.member)
        extension_url = f"/api/loans/{loan.id}/extend_due_date/"
        response = self.client.post(extension_url, {'additional_days': additional_days})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data.get('message'), f"Loan return date extended by {additional_days} days.")
