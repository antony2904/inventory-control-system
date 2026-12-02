"""Pure input validation helpers enforcing inventory business rules."""

from datetime import datetime

from inventory.exceptions import ValidationError

VALID_MOVEMENT_TYPES = ("RECEIVE", "ISSUE")


def validate_non_empty_text(value: str, field_name: str) -> str:
    """Ensure a string field is non-blank and return the trimmed value."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} cannot be blank.")
    return value.strip()


def validate_sku(sku: str) -> str:
    """Validate and normalize a SKU to trimmed uppercase text."""
    cleaned = validate_non_empty_text(sku, "SKU").upper()
    if " " in cleaned:
        raise ValidationError("SKU cannot contain spaces.")
    return cleaned


def validate_positive_price(price: float) -> float:
    """Ensure unit price is a valid number strictly greater than zero."""
    if isinstance(price, bool) or not isinstance(price, (int, float)):
        raise ValidationError("Unit price must be a numeric value.")
    if price <= 0:
        raise ValidationError("Unit price must be greater than 0.")
    return round(float(price), 2)


def validate_positive_quantity(quantity: int, field_name: str = "Quantity") -> int:
    """Ensure a quantity is a positive integer (> 0)."""
    if isinstance(quantity, bool) or not isinstance(quantity, int):
        raise ValidationError(f"{field_name} must be a whole number.")
    if quantity <= 0:
        raise ValidationError(f"{field_name} must be greater than 0.")
    return quantity


def validate_reorder_level(reorder_level: int) -> int:
    """Ensure reorder level is a non-negative integer (>= 0)."""
    if isinstance(reorder_level, bool) or not isinstance(reorder_level, int):
        raise ValidationError("Reorder level must be a whole number.")
    if reorder_level < 0:
        raise ValidationError("Reorder level cannot be negative.")
    return reorder_level


def validate_movement_type(movement_type: str) -> str:
    """Validate and normalize movement type to 'RECEIVE' or 'ISSUE'."""
    cleaned = validate_non_empty_text(movement_type, "Movement type").upper()
    if cleaned not in VALID_MOVEMENT_TYPES:
        raise ValidationError(
            f"Invalid movement type '{movement_type}'. Must be RECEIVE or ISSUE."
        )
    return cleaned


def validate_iso_date(date_str: str) -> str:
    """Validate a YYYY-MM-DD calendar date string."""
    cleaned = validate_non_empty_text(date_str, "Date")
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise ValidationError("Date must be in YYYY-MM-DD format.") from exc
    return cleaned
