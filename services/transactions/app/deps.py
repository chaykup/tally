"""The ownership rule shared by customers, orders and invoices."""

from sqlalchemy import ColumnElement, true

from app.models import Customer
from tally_common.security import CurrentUser


def owned_by(user: CurrentUser) -> ColumnElement[bool]:
    """Which customers' records a user may see. The query must include Customer."""
    if user.role == "admin":
        return true()
    if user.role == "sales":
        return Customer.sales_rep_id == user.user_id  # reps see only their accounts
    return Customer.user_id == user.user_id  # customers see only their own
