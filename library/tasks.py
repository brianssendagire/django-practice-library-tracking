from smtplib import SMTPException

from celery import shared_task, group
from django.db import transaction
from django.utils import timezone

from .models import Loan
from django.core.mail import send_mail, get_connection, EmailMessage
from django.conf import settings
from library.loan_service import LoanService, send_overdue_notifications


#
# @shared_task(bind=True, max_retries=3)
# def send_loan_notification(self, loan_id):
#     try:
#         loan = Loan.objects.get(id=loan_id)
#         member_email = loan.member.user.email
#         book_title = loan.book.title
#         send_mail(
#             subject='Book Loaned Successfully',
#             message=f'Hello {loan.member.user.username},\n\nYou have successfully loaned "{book_title}".\nPlease return it by the due date.',
#             from_email=settings.DEFAULT_FROM_EMAIL,
#             recipient_list=[member_email],
#             fail_silently=False,
#         )
#     except Loan.DoesNotExist as ex:
#         self.retry(exc=ex, countdown=60)

@shared_task(bind=True, max_retries=3)
def send_loan_notification(self, loan_id):
    try:
        LoanService(loan_id).notify_loan_application()
    except Exception as ex:
        self.retry(exc=ex, countdown=60)


@shared_task
def schedule_overdue_loans():
    today = timezone.now().date()

    # Query ids of expired, not overdue_notified
    queryset = Loan.objects.filter(due_date__lt=today, overdue_notified=False, is_returned=False) \
        .values_list('id', flat=True)

    # Split work into smaller tasks
    CHUNK_SIZE = 1000
    chunk = []
    jobs = []

    for loan_id in queryset.iterator(chunk_size=CHUNK_SIZE):  # control memory usage with chunk
        chunk.append(loan_id)

        if len(chunk) >= CHUNK_SIZE:
            jobs.append(send_overdue_notifications.s(chunk))
            chunk.clear()

    if chunk:
        jobs.append(send_overdue_notifications.s(chunk))

    # group the jobs and apply_async()
    group(jobs).apply_async()


@shared_task(bind=True, max_retries=3)
def send_overdue_notifications_task(self, loan_ids):
    try:
        return send_overdue_notifications(loan_ids)
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60)
