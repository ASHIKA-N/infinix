from decimal import Decimal
from io import BytesIO
from urllib.parse import quote, urlencode

import segno

from app.core.config import get_settings
from app.core.exceptions import AppError


def configured():
    cfg = get_settings()
    return bool(cfg.upi_payee_address and cfg.upi_payee_name)


def payment_uri(order_id: int, amount: Decimal) -> str:
    if not configured() or amount <= 0:
        raise AppError("Payment QR unavailable. Contact the counter.", 503)
    cfg = get_settings()
    params = {
        "pa": cfg.upi_payee_address,
        "pn": cfg.upi_payee_name,
        "am": format(amount, ".2f"),
        "cu": "INR",
        "tn": f"Order {order_id}",
    }
    return "upi://pay?" + urlencode(params, quote_via=quote)


def order_qr(order) -> bytes:
    output = BytesIO()
    segno.make_qr(payment_uri(order.id, order.total_amount), error="m").save(
        output, kind="png", scale=10, border=4
    )
    return output.getvalue()
