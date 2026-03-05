# exceptions.py
class LoanLimitExceeded(Exception):
    pass


class BookNotAvailable(Exception):
    pass


class LoanAlreadyExists(Exception):
    pass
