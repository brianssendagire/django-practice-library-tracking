from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail, get_connection, EmailMessage
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from library.models import Loan, Book, Member
from .exceptions import LoanLimitExceeded, BookNotAvailable, LoanAlreadyExists


class BookService:
    MAX_ACTIVE_LOANS = 3

    def __init__(self, book_id):
        self.book_id = book_id

    def borrow_book(self, member_id: int):
        with transaction.atomic():
            # Lock the book row to prevent concurrent modifications
            book = Book.objects.select_for_update().get(id=self.book_id)

            # Check if book has available copies
            if book.available_copies < 1:
                raise BookNotAvailable("No available copies for this book")

            # Get member
            member = Member.objects.get(id=member_id)

            # Check active loans
            active_loans = Loan.objects.filter(member=member, is_returned=False).count()
            if active_loans >= self.MAX_ACTIVE_LOANS:
                raise LoanLimitExceeded("Member has reached maximum active loans")

            # Check if member already borrowed this book
            if Loan.objects.filter(book=book, member=member, is_returned=False).exists():
                raise LoanAlreadyExists("Member already borrowed this book")

            # Create loan
            loan = Loan.objects.create(book=book, member=member, loan_date=timezone.now())

            # Decrement available copies safely using F() expression
            book.available_copies = F('available_copies') - 1
            book.save(update_fields=['available_copies'])

            loan.refresh_from_db()

        return loan


class LoanService:

    def __init__(self, loan_id: int):
        self.loan_id = loan_id

    def extend_due_date(self, additional_days: int):
        """
        Safely extend the due date of a loan.
        Raises:
            Loan.DoesNotExist if loan not found
            ValueError if additional_days <= 0
        """
        if additional_days <= 0:
            raise ValueError("Additional_days must be a positive integer.")

        # Check returned book

        with transaction.atomic():
            # Lock the row to prevent concurrent modifications
            loan = Loan.objects.select_for_update().get(id=self.loan_id)

            # Ensure return_date is not in the past
            today = timezone.now().date()
            if loan.return_date and loan.return_date < today:
                raise ValueError("Cannot extend due date for a returned loan.")

            # Update using F() expression for concurrency safety
            loan.loan_date = F('loan_date') + timedelta(days=additional_days)
            loan.save(update_fields=['loan_date'])

            # Refresh from DB to resolve F() expression
            loan.refresh_from_db()

            member_email = loan.member.user.email
            book_title = loan.book.title
            loan_date = loan.loan_date

            transaction.on_commit(lambda: send_mail(
                subject='Book extension successful',
                message=f'Hello {loan.member.user.username},\n\nYou have successfully extended your loan of '
                        f'"{book_title} to {loan_date}".\n.',
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[member_email],
                fail_silently=False,
            ))

            return loan

    def notify_loan_application(self):
        with transaction.atomic():
            loan = Loan.objects.select_for_update().get(id=self.loan_id)
            member_email = loan.member.user.email
            book_title = loan.book.title
            # Add notified check -> Idempotency
            if loan.application_notified:
                return False

            loan.application_notified = True
            loan.save(update_fields=['application_notified'])

            loan.refresh_from_db()

            transaction.on_commit(lambda: send_mail(
                subject='Book Loaned Successfully',
                message=f'Hello {loan.member.user.username},\n\nYou have successfully loaned "{book_title}".\nPlease return it by the due date.',
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[member_email],
                fail_silently=False,
            ))

            return True


def send_overdue_notifications(loan_ids: list[int]) -> int:
    """
    Sends overdue notifications for given loan IDs.
    Returns number of successfully processed loans.
    """

    loans = (
        Loan.objects
        .filter(id__in=loan_ids, overdue_notified=False, is_returned=False)
        .select_related("member__user", "book")
        .only(
            "id",
            "member__user__email",
            "member__user__username",
            "book__title",
        )
    )

    emails = []
    processed_ids = []

    connection = get_connection()

    for loan in loans:
        email_address = loan.member.user.email
        if not email_address:
            continue

        email = EmailMessage(
            subject="Loan for book overdue",
            body=(
                f"Greetings {loan.member.user.username}!\n\n"
                f"Your loan for book '{loan.book.title}' is overdue.\n"
                f"Please return it."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email_address],
            connection=connection,
        )

        emails.append(email)
        processed_ids.append(loan.id)

    if not emails:
        return 0

    # Send emails first
    connection.send_messages(emails)

    # Update DB only if sending succeeds
    with transaction.atomic():
        Loan.objects.filter(id__in=processed_ids).update(
            overdue_notified=True
        )

    return len(processed_ids)
