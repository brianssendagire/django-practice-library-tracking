from django.db import models
from django.contrib.auth.models import User


class Author(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    biography = models.TextField(blank=True)

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Book(models.Model):
    GENRE_CHOICES = [
        ('fiction', 'Fiction'),
        ('nonfiction', 'Non-Fiction'),
        ('sci-fi', 'Sci-Fi'),
        ('biography', 'Biography'),
        # Add more genres as needed
    ]

    title = models.CharField(max_length=200)
    author = models.ForeignKey(Author, related_name='books', on_delete=models.CASCADE)
    isbn = models.CharField(max_length=13, unique=True)
    genre = models.CharField(max_length=50, choices=GENRE_CHOICES)
    available_copies = models.PositiveIntegerField(default=1)

    def __str__(self):
        return self.title


class Member(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    membership_date = models.DateField(auto_now_add=True)

    # Add more fields if necessary

    def __str__(self):
        return self.user.username


class Loan(models.Model):
    book = models.ForeignKey(Book, related_name='loans', on_delete=models.CASCADE)
    member = models.ForeignKey(Member, related_name='loans', on_delete=models.CASCADE)
    loan_date = models.DateField(auto_now_add=True)
    return_date = models.DateField(null=True, blank=True)
    is_returned = models.BooleanField(default=False)
    application_notified = models.BooleanField(default=False)  # Added
    overdue_notified = models.BooleanField(default=False)  # Added

    def __str__(self):
        return f"{self.book.title} loaned to {self.member.user.username}"

    class Meta:  # Added
        ordering = ['-loan_date']  # Added
        constraints = [  # Added
            models.UniqueConstraint(
                fields=['book', 'member'],
                condition=models.Q(is_returned=False),
                name='unique_book_by_member_unreturned',
                violation_error_message='Book was loaned and not returned by member'
            ),
        ]
        indexes = [models.Index(fields=['book', 'member'])]  # Added
