from rest_framework import viewsets, status
from rest_framework.response import Response

from .exceptions import LoanAlreadyExists, LoanLimitExceeded, BookNotAvailable
from .loan_service import LoanService, BookService
from .models import Author, Book, Member, Loan
from .pagination import CustomPagination
from .serializers import AuthorSerializer, BookSerializer, MemberSerializer, LoanSerializer
from rest_framework.decorators import action
from django.utils import timezone
from .tasks import send_loan_notification


class AuthorViewSet(viewsets.ModelViewSet):
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer


class BookViewSet(viewsets.ModelViewSet):
    queryset = Book.objects.all()
    serializer_class = BookSerializer
    pagination_class = CustomPagination

    @action(detail=True, methods=['post'])
    def loan(self, request, pk=None):
        book = self.get_object()
        member_id = request.data.get('member_id')
        if not member_id:
            return Response(
                {"error": "member_id is required"},
                status=status.HTTP_400_BAD_REQUEST
            )

        service = BookService(book_id=pk)

        try:
            loan = service.borrow_book(member_id)
            send_loan_notification.delay(loan.id)

            return Response(
                {"status": "Book loaned successfully."},
                status=status.HTTP_201_CREATED
            )
        except Member.DoesNotExist:
            return Response({'error': 'Member does not exist.'}, status=status.HTTP_400_BAD_REQUEST)
        except (BookNotAvailable, LoanLimitExceeded, LoanAlreadyExists) as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'])
    def return_book(self, request, pk=None):
        book = self.get_object()
        member_id = request.data.get('member_id')
        try:
            loan = Loan.objects.get(book=book, member__id=member_id, is_returned=False)
        except Loan.DoesNotExist:
            return Response({'error': 'Active loan does not exist.'}, status=status.HTTP_400_BAD_REQUEST)
        loan.is_returned = True
        loan.return_date = timezone.now().date()
        loan.save()
        book.available_copies += 1
        book.save()
        return Response({'status': 'Book returned successfully.'}, status=status.HTTP_200_OK)


class MemberViewSet(viewsets.ModelViewSet):
    queryset = Member.objects.all()
    serializer_class = MemberSerializer


# class LoanViewSet(viewsets.ModelViewSet):
#     queryset = Loan.objects.all()
#     serializer_class = LoanSerializer

# class LoanViewSet(viewsets.ModelViewSet):
#     queryset = Loan.objects.all()
#     serializer_class = LoanSerializer
#
#     @action(detail=True, methods=["post"])
#     def extend_due_date(self, request, pk=None):
#         loan = self.get_object()
#         today = timezone.now().date()
#
#         if loan.due_date and loan.due_date > today:
#             return Response(
#                 {"status": "Book is already overdue."},
#                 status=status.HTTP_400_BAD_REQUEST,
#             )
#
#         serializer = ExtendDueDateSerializer(data=request.data)
#         serializer.is_valid(raise_exception=True)
#         additional_days = serializer.validated_data("additional_days")
#         loan.due_date = (loan.due_date or today) + timedelta(days=additional_days)
#         loan.save(update_fields=["due_date"])
#
#         return Response(
#             {{"status": "Successful", "updated": LoanSerializer(loan).data}}
#         )

class LoanViewSet(viewsets.ModelViewSet):
    queryset = Loan.objects.all()
    serializer_class = LoanSerializer
    pagination_class = CustomPagination

    @action(detail=True, methods=['post'])
    def extend_due_date(self, request, pk=None):
        try:
            additional_days = int(request.data.get('additional_days', 0))
        except (ValueError, TypeError):
            return Response({'error': 'additional_days must be a positive integer.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            loan = LoanService(pk).extend_due_date(additional_days)
        except Loan.DoesNotExist:
            return Response({'error': 'Active loan does not exist.'}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as ve:
            return Response({'error': str(ve)}, status=status.HTTP_400_BAD_REQUEST)

        serializer = self.get_serializer(loan)
        return Response({
            "message": f"Loan return date extended by {additional_days} days.",
            "updated_loan": serializer.data
        }, status=status.HTTP_200_OK)
