import random
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from library.models import Author, Book, Member, Loan


class Command(BaseCommand):
    help = "Seeding database using bulk operations"

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.WARNING("Starting seed..."))

        # Wrap everything in a transaction so if one part fails, nothing is saved
        with transaction.atomic():
            # Faster Cleanup
            Loan.objects.all().delete()
            Member.objects.all().delete()
            Book.objects.all().delete()
            Author.objects.all().delete()
            User.objects.exclude(is_superuser=True).delete()

            # Bulk Create Authors
            authors = Author.objects.bulk_create([
                Author(first_name=f"Test{i}", last_name=f"Author{i}", biography=f"Biography {i}")
                for i in range(10)
            ])

            # Bulk Create Books
            genres = ["fiction", "nonfiction", "sci-fi", "biography"]
            books_to_create = [
                Book(
                    title=f"Book {i}",
                    author=random.choice(authors),
                    isbn=f"357{i:010d}",
                    genre=random.choice(genres),
                    available_copies=random.randint(10, 20),
                )
                for i in range(50)
            ]
            books = Book.objects.bulk_create(books_to_create)

            # Bulk Create Users & Members
            users_to_create = [
                User(username=f"user_{i}", email=f"user_{i}@example.com", password=make_password("P@ssw0rd26"))
                for i in range(20)
            ]
            users = User.objects.bulk_create(users_to_create)

            members = Member.objects.bulk_create([
                Member(user=u) for u in users
            ])

            # Logic-Heavy Bulk Create: Loans
            # We separate logic from DB hits
            loans_to_create = []
            active_loan_pairs = set()
            today = timezone.now().date()

            for i in range(100):
                book = random.choice(books)
                member = random.choice(members)
                # Determine state
                is_returned = random.choice([True, False])
                loan_date = today - timedelta(days=random.randint(5, 30))

                if not is_returned:
                    pair = (book.id, member.id)
                    if pair in active_loan_pairs:
                        continue  # Skip this iteration to avoid duplicate
                    active_loan_pairs.add(pair)

                return_date = loan_date + timedelta(days=random.randint(1, 5)) if is_returned else None

                loans_to_create.append(Loan(
                    book=book,
                    member=member,
                    loan_date=loan_date,
                    is_returned=is_returned,
                    return_date=return_date,
                ))

            Loan.objects.bulk_create(loans_to_create)

        self.stdout.write(self.style.SUCCESS(f"Successfully seeded {len(books)} books and {len(loans_to_create)} loans."))
