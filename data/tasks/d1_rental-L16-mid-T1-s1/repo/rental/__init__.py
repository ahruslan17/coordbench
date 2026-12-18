"""Rental service package. See spec.md."""


class DomainError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


class RentalService:
    def __init__(self, clock):
        raise NotImplementedError
