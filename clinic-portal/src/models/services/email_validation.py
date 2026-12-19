"""Email-validation strategies for demo and production account policies."""

from typing import Protocol

import email_validator


class EmailValidationStrategy(Protocol):
    """Policy interface consumed by the registration and login forms."""

    def validate(self, address: str) -> None:
        """Validate an address, raising EmailNotValidError when it is invalid."""


class PublicEmailValidationStrategy:
    """Accept ordinary public email domains; reject reserved test domains."""

    def validate(self, address: str) -> None:
        email_validator.validate_email(
            address,
            check_deliverability=False,
            test_environment=False,
        )


class DemoEmailValidationStrategy:
    """Also accept reserved domains used by the seeded local demo accounts."""

    def validate(self, address: str) -> None:
        email_validator.validate_email(
            address,
            check_deliverability=False,
            test_environment=True,
        )


def email_validation_strategy(allow_reserved_tlds: bool) -> EmailValidationStrategy:
    """Select the app-scoped email policy from its environment configuration."""

    if allow_reserved_tlds:
        return DemoEmailValidationStrategy()
    return PublicEmailValidationStrategy()
