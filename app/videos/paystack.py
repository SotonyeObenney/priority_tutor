import requests
from flask import current_app
from sqlalchemy.exc import IntegrityError

from ..models import Purchase

PAYSTACK_TIMEOUT_SECONDS = 10


def get_paystack_secret_key() -> str | None:
    """Return the configured Paystack secret key, supporting legacy test env var."""
    return (
        current_app.config.get("PAYSTACK_SECRET_KEY")
        or current_app.config.get("PAYSTACK_API_TEST_SKEY")
    )


def initialize_transaction(email, amount, callback_url, metadata):
    """Initialize a Paystack transaction and return the checkout authorization URL."""
    secret_key = get_paystack_secret_key()
    if not secret_key:
        current_app.logger.error("Paystack secret key is not configured")
        return False

    headers = {
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
    }
    url = "https://api.paystack.co/transaction/initialize"

    try:
        response = requests.post(
            url,
            headers=headers,
            json={
                "email": email,
                "amount": amount,
                "metadata": metadata,
                "callback_url": callback_url,
            },
            timeout=PAYSTACK_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        body = response.json()
        if not body.get("status"):
            return False
        return body["data"]["authorization_url"]
    except (KeyError, TypeError, ValueError, requests.RequestException) as exc:
        current_app.logger.warning("Paystack initialize_transaction failed: %s", exc)
        return False


def verify_transaction(reference):
    """Verify a Paystack transaction by reference and return the JSON payload or False."""
    if not reference:
        return False

    secret_key = get_paystack_secret_key()
    if not secret_key:
        current_app.logger.error("Paystack secret key is not configured")
        return False

    try:
        response = requests.get(
            f"https://api.paystack.co/transaction/verify/{reference}",
            headers={"Authorization": f"Bearer {secret_key}"},
            timeout=PAYSTACK_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json()
    except (ValueError, requests.RequestException) as exc:
        current_app.logger.warning("Paystack verify_transaction failed: %s", exc)
        return False


def record_purchase(student_id, video_id, amount, reference, db_object):
    """Persist a purchase idempotently across duplicate references or concurrent retries."""
    existing = Purchase.query.filter(
        (Purchase.paystack_reference == reference)
        | ((Purchase.student_id == student_id) & (Purchase.video_id == video_id))
    ).first()
    if existing:
        return "OK", 200

    new_purchase = Purchase(
        student_id=student_id,
        video_id=video_id,
        amount_paid=amount,
        paystack_reference=reference,
    )
    db_object.session.add(new_purchase)
    try:
        db_object.session.commit()
    except IntegrityError:
        db_object.session.rollback()
    return "OK", 200
