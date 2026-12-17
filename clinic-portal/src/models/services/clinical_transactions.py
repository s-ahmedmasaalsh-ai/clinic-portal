"""Transaction boundary for clinical/pharmacy commands (not for nested writes)."""

from functools import wraps

from sqlalchemy.exc import IntegrityError, OperationalError

from src.exceptions import AccessDenied, Conflict, ValidationError
from src.extensions import db
from src.models.entities.user import AuditLog

MAX_QUANTITY = 1_000_000_000
MAX_DURATION_DAYS = 3650
MAX_ITEMS = 20


def require_actor(actor, role):
    if actor.role != role or not actor.is_active:
        raise AccessDenied("This operation is not allowed for this account.")


def record_audit(actor, action, entity, entity_id):
    """Add an audit row to the caller's current transaction."""
    db.session.add(
        AuditLog(
            user_id=actor.id,
            action=action,
            entity=entity,
            entity_id=entity_id,
        )
    )


def validated_text(value, label, max_length):
    value = value.strip() if isinstance(value, str) else ""
    if not value or len(value) > max_length:
        raise ValidationError(f"{label} must contain 1–{max_length} characters.")
    return value


def validated_int(value, label, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValidationError(f"{label} must be between {minimum} and {maximum}.")
    return value


def atomic_command(function):
    @wraps(function)
    def run(*args, **kwargs):
        try:
            result = function(*args, **kwargs)
            db.session.commit()
            return result
        except IntegrityError as exc:
            db.session.rollback()
            raise Conflict("The change conflicts with existing records. Refresh and try again.") from exc
        except OperationalError as exc:
            db.session.rollback()
            code = getattr(exc.orig, "sqlite_errorcode", 0) or 0
            args = getattr(exc.orig, "args", ())
            if code & 0xff in (5, 6) or (args and args[0] in (1205, 1213)):
                raise Conflict("Another change is in progress. Refresh and try again.") from exc
            raise
        except Exception:
            db.session.rollback()
            raise
    return run
