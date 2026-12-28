"""Personalized abandoned-cart and inactive-customer email campaigns."""

import html
import logging
import re
import smtplib
import ssl
import threading
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr
from uuid import uuid4

from app.config import gmail_app_password_configuration_error, normalize_gmail_app_password
from app.recommendations import recommend_products


logger = logging.getLogger(__name__)


CAMPAIGNS = {
    "abandoned_cart": {
        "name": "Abandoned cart",
        "description": "Customers whose latest cart activity is at least the configured age.",
    },
    "inactive_customer": {
        "name": "Inactive customers",
        "description": "Customers with no recent activity within the configured window.",
    },
}

GMAIL_RECIPIENT_PATTERN = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{0,62}[A-Za-z0-9]@gmail\.com",
    re.IGNORECASE,
)


def validate_gmail_recipient(value: str) -> str:
    recipient = value.strip()
    if (
        len(recipient) > 254
        or ".." in recipient
        or not GMAIL_RECIPIENT_PATTERN.fullmatch(recipient)
    ):
        raise ValueError("Enter a valid Gmail address, such as name@gmail.com.")
    return recipient


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except (TypeError, ValueError):
        return None


class EmailCampaignManager:
    def __init__(self, settings, store):
        self.settings = settings
        self.store = store
        self._run_lock = threading.Lock()

    def overview(self) -> dict:
        return {
            "test_mode": self.settings.campaign_test_mode,
            "test_email": self.settings.test_email,
            "email_configured": bool(
                self.settings.gmail_address.strip()
                and not gmail_app_password_configuration_error(self.settings.gmail_app_password)
            ),
            "schedule_hours": self.settings.campaign_schedule_hours,
            "send_log": self.store.read_collection("campaign_logs")[-50:][::-1],
            "campaigns": [
                {"id": campaign_id, **details}
                for campaign_id, details in CAMPAIGNS.items()
            ],
        }

    def run_campaign(self, campaign_id: str) -> dict:
        if campaign_id not in CAMPAIGNS:
            raise ValueError("Unknown email campaign")

        with self._run_lock:
            customers = self.store.read_collection("customers")
            products = self.store.read_collection("products")
            events = self.store.read_collection("events")
            carts = self.store.read_collection("carts")
            log = self.store.read_collection("campaign_logs")
            candidates = self._candidates(campaign_id, customers, products, carts)
            sent_keys = {
                (entry.get("campaign_id"), entry.get("customer_id"))
                for entry in log
                if entry.get("status") in {"sent", "sending"}
            }
            can_send = bool(
                self.settings.gmail_address.strip()
                and not gmail_app_password_configuration_error(self.settings.gmail_app_password)
            )
            if self.settings.campaign_test_mode:
                can_send = can_send and bool(self.settings.test_email.strip())
            consents = self.store.read_collection("marketing_consents")

            counts = {"sent": 0, "preview": 0, "skipped": 0, "failed": 0}
            previews = []
            for candidate in candidates:
                key = (campaign_id, candidate["customer"]["id"])
                if key in sent_keys:
                    counts["skipped"] += 1
                    continue

                message = self._build_message(campaign_id, candidate)
                recipient = (
                    self.settings.test_email.strip()
                    if self.settings.campaign_test_mode
                    else (candidate["customer"].get("email") or "").strip()
                )
                entry = {
                    "id": f"campaign-{uuid4().hex[:12]}",
                    "campaign_id": campaign_id,
                    "campaign_name": CAMPAIGNS[campaign_id]["name"],
                    "customer_id": candidate["customer"]["id"],
                    "customer_name": candidate["customer"].get("name", "Customer"),
                    "recipient": recipient,
                    "test_mode": self.settings.campaign_test_mode,
                    "subject": message["subject"],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }

                if not self.settings.campaign_test_mode and not any(
                    consent.get("consented") is True
                    and consent.get("channel") == "email"
                    and (consent.get("user_id") or consent.get("customer_id")) == candidate["customer"].get("id")
                    for consent in consents
                ):
                    entry["status"] = "skipped"
                    entry["detail"] = "Email marketing consent is not recorded."
                    log.append(entry)
                    counts["skipped"] += 1
                    continue

                if not can_send or not recipient:
                    entry["status"] = "preview"
                    entry["detail"] = self._preview_reason(recipient)
                    log.append(entry)
                    counts["preview"] += 1
                    if len(previews) < 3:
                        previews.append({**entry, **message})
                    continue

                # Persist an in-flight marker before calling Gmail. If the process
                # stops mid-request, later scheduler runs won't send a duplicate.
                entry["status"] = "sending"
                log.append(entry)
                self.store.write_collection("campaign_logs", log)
                try:
                    self._send_email(recipient, message)
                    entry["status"] = "sent"
                    entry["detail"] = "Delivered to the configured recipient."
                    counts["sent"] += 1
                except Exception as error:
                    entry["status"] = "failed"
                    entry["detail"] = self._delivery_error(error)
                    counts["failed"] += 1
                self.store.write_collection("campaign_logs", log)

            if counts["preview"] or counts["skipped"]:
                self.store.write_collection("campaign_logs", log)
            return {
                "campaign_id": campaign_id,
                "campaign_name": CAMPAIGNS[campaign_id]["name"],
                "test_mode": self.settings.campaign_test_mode,
                "email_configured": bool(
                    self.settings.gmail_address.strip()
                    and not gmail_app_password_configuration_error(self.settings.gmail_app_password)
                ),
                "candidate_count": len(candidates),
                "summary": counts,
                "previews": previews,
                "send_log": log[-50:][::-1],
            }

    def send_test_email(self) -> dict:
        """Send one manual diagnostic email to TEST_EMAIL only."""
        with self._run_lock:
            recipient = self.settings.test_email.strip()
            message = {
                "subject": "STREETLANE Gmail SMTP test",
                "text": "This is a one-message Gmail SMTP test from STREETLANE. It was addressed only to TEST_EMAIL.",
                "html": (
                    '<div style="font-family:Arial,sans-serif;color:#161616">'
                    '<h1 style="color:#e5232d">STREETLANE</h1>'
                    '<p>This is a one-message Gmail SMTP test. It was addressed only to TEST_EMAIL.</p>'
                    '</div>'
                ),
            }
            entry = {
                "id": f"campaign-{uuid4().hex[:12]}",
                "campaign_id": "test_email",
                "campaign_name": "Send test email",
                "customer_id": "test-email",
                "customer_name": "Manual test",
                "recipient": recipient,
                "test_mode": True,
                "subject": message["subject"],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            log = self.store.read_collection("campaign_logs")
            if (
                not recipient
                or not self.settings.gmail_address.strip()
                or gmail_app_password_configuration_error(self.settings.gmail_app_password)
            ):
                entry["status"] = "preview"
                entry["detail"] = self._preview_reason(recipient)
                log.append(entry)
                self.store.write_collection("campaign_logs", log)
                return {**entry, "text": message["text"], "status": "preview", "send_log": log[-50:][::-1]}

            # The recipient is taken only from TEST_EMAIL; this method accepts no
            # customer ID or arbitrary address from the request.
            entry["status"] = "sending"
            log.append(entry)
            self.store.write_collection("campaign_logs", log)
            try:
                self._send_email(recipient, message)
                entry["status"] = "sent"
                entry["detail"] = "Gmail SMTP accepted the test message."
            except Exception as error:
                entry["status"] = "failed"
                entry["detail"] = self._delivery_error(error)
            self.store.write_collection("campaign_logs", log)
            return {**entry, "text": message["text"], "send_log": log[-50:][::-1]}

    def send_manual_test_email(self, recipient: str) -> dict:
        """Send one test message only to the explicitly authorized recipient."""
        if not self.settings.campaign_test_mode:
            raise RuntimeError("Manual test email is available only when CAMPAIGN_TEST_MODE=true.")
        recipient = validate_gmail_recipient(recipient)
        with self._run_lock:
            message = {
                "subject": "STREETLANE campaign email test",
                "text": (
                    "This is a one-message test campaign email requested from the "
                    "STREETLANE admin dashboard. It was sent only to the address entered."
                ),
                "html": (
                    '<div style="font-family:Arial,sans-serif;color:#161616">'
                    '<h1 style="color:#e5232d">STREETLANE</h1>'
                    '<p>This is a one-message test campaign email requested from the admin dashboard. '
                    'It was sent only to the address entered.</p></div>'
                ),
            }
            entry = {
                "id": f"campaign-{uuid4().hex[:12]}",
                "campaign_id": "manual_test_email",
                "campaign_name": "Manual recipient test email",
                "customer_id": "manual-test",
                "customer_name": "Admin test",
                "recipient": recipient,
                "test_mode": True,
                "subject": message["subject"],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            log = self.store.read_collection("campaign_logs")
            if not self.settings.gmail_address.strip() or gmail_app_password_configuration_error(
                self.settings.gmail_app_password
            ):
                entry["status"] = "preview"
                entry["detail"] = self._preview_reason(recipient)
                log.append(entry)
                self.store.write_collection("campaign_logs", log)
                return {**entry, "text": message["text"], "send_log": log[-50:][::-1]}

            entry["status"] = "sending"
            log.append(entry)
            self.store.write_collection("campaign_logs", log)
            try:
                self._send_email(recipient, message)
                entry["status"] = "sent"
                entry["detail"] = "Gmail SMTP accepted the one-message test email."
            except Exception as error:
                entry["status"] = "failed"
                entry["detail"] = self._delivery_error(error)
            self.store.write_collection("campaign_logs", log)
            return {**entry, "text": message["text"], "send_log": log[-50:][::-1]}

    def _candidates(self, campaign_id, customers, products, carts):
        now = datetime.now(timezone.utc)
        products_by_id = {product["id"]: product for product in products}
        events = self.store.read_collection("events")
        result = []

        if campaign_id == "abandoned_cart":
            carts_by_customer = {}
            for row in carts:
                product = products_by_id.get(row.get("product_id"))
                if product:
                    carts_by_customer.setdefault(row["customer_id"], []).append({
                        **product,
                        "quantity": row.get("quantity", 1),
                        "added_at": row.get("added_at"),
                    })
            cutoff = now - timedelta(hours=self.settings.campaign_abandoned_hours)
            for customer in customers:
                items = carts_by_customer.get(customer["id"], [])
                latest = max(
                    (timestamp for item in items if (timestamp := parse_datetime(item.get("added_at")))),
                    default=None,
                )
                if items and latest and latest <= cutoff:
                    result.append({"customer": customer, "cart_items": items})
        else:
            cutoff = now - timedelta(days=self.settings.campaign_inactive_days)
            for customer in customers:
                last_active = parse_datetime(customer.get("last_active_at"))
                is_inactive = bool(customer.get("is_inactive")) or bool(last_active and last_active <= cutoff)
                if is_inactive:
                    result.append({"customer": customer, "cart_items": []})

        for candidate in result:
            suggestions = recommend_products(
                candidate["customer"]["id"], products, events, limit=len(products),
            )
            cart_ids = {item["id"] for item in candidate["cart_items"]}
            candidate["recommendations"] = [
                product for product in suggestions if product["id"] not in cart_ids
            ][:3]
        return result

    def _build_message(self, campaign_id: str, candidate: dict) -> dict:
        customer = candidate["customer"]
        name = customer.get("name") or "there"
        recommendations = candidate.get("recommendations", [])
        lines = [f"Hi {name},", ""]
        if campaign_id == "abandoned_cart":
            lines.append("Your STREETLANE cart is still here:")
            for product in candidate["cart_items"]:
                lines.append(f"- {product['name']} × {product['quantity']} — ₹{product['price']:,}")
            lines.append("")
        else:
            lines.extend(["A few fresh picks are ready for your next rotation:", ""])
        lines.append("Picked for you:")
        for product in recommendations:
            lines.append(f"- {product['name']} — ₹{product['price']:,}")
        lines.extend(["", "Browse the latest at STREETLANE.", "This is a fictional demo store email."])
        plain_text = "\n".join(lines)
        escaped = "<br>".join(html.escape(line) for line in lines)
        subject = (
            f"{name}, your STREETLANE cart is waiting"
            if campaign_id == "abandoned_cart"
            else f"{name}, fresh STREETLANE picks for you"
        )
        return {
            "subject": subject,
            "text": plain_text,
            "html": (
                '<div style="font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#161616">'
                '<h1 style="color:#e5232d">STREETLANE</h1>'
                f"<p>{escaped}</p></div>"
            ),
        }

    def _send_email(self, recipient: str, message: dict) -> None:
        email = EmailMessage()
        email["From"] = formataddr(("STREETLANE", self.settings.gmail_address.strip()))
        email["To"] = recipient
        email["Subject"] = message["subject"]
        email.set_content(message["text"])
        email.add_alternative(message["html"], subtype="html")
        app_password_error = gmail_app_password_configuration_error(self.settings.gmail_app_password)
        if app_password_error:
            raise GmailAppPasswordConfigurationError(app_password_error)
        app_password = normalize_gmail_app_password(self.settings.gmail_app_password)
        stage = "SMTP connection"
        try:
            with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
                stage = "initial EHLO"
                smtp.ehlo()
                stage = "STARTTLS handshake"
                smtp.starttls(context=ssl.create_default_context())
                stage = "second EHLO"
                smtp.ehlo()
                stage = "Gmail authentication"
                smtp.login(self.settings.gmail_address.strip(), app_password)
                stage = "sending message"
                smtp.send_message(email)
        except Exception as error:
            detail = str(error) or type(error).__name__
            # SMTP errors can include account/recipient values or protocol data.
            # Scrub those values and all message fields before writing diagnostics.
            sensitive_values = (
                app_password,
                self.settings.gmail_address.strip(),
                recipient,
                message.get("subject", ""),
                message.get("text", ""),
                message.get("html", ""),
            )
            for value in sensitive_values:
                if value:
                    detail = detail.replace(value, "[redacted]")
            detail = " ".join(detail.split())[:240]
            logger.error(
                "Gmail SMTP delivery failed at stage=%s exception_type=%s detail=%s",
                stage,
                type(error).__name__,
                detail,
            )
            raise

    def _preview_reason(self, recipient: str) -> str:
        if not self.settings.gmail_address.strip():
            return "Preview only: set GMAIL_ADDRESS to enable delivery."
        app_password_error = gmail_app_password_configuration_error(self.settings.gmail_app_password)
        if app_password_error:
            return f"Preview only: {app_password_error}"
        if self.settings.campaign_test_mode and not recipient:
            return "Preview only: set TEST_EMAIL to enable test delivery."
        return "Preview only: recipient email is unavailable."

    def _delivery_error(self, error: Exception) -> str:
        if isinstance(error, GmailAppPasswordConfigurationError):
            return str(error)
        if isinstance(error, smtplib.SMTPRecipientsRefused):
            response = next(iter(error.recipients.values()), None)
            if response:
                code, raw_message = response
                detail = self._safe_delivery_detail(raw_message, error)
                return f"Gmail SMTP recipient error {code}: {detail[:240]}"
        if isinstance(error, smtplib.SMTPAuthenticationError):
            code, raw_message = error.smtp_code, error.smtp_error
            detail = self._safe_delivery_detail(raw_message, error)
            return f"Gmail SMTP authentication error {code}: {detail[:240]}"
        if isinstance(error, smtplib.SMTPResponseException):
            code, raw_message = error.smtp_code, error.smtp_error
            detail = self._safe_delivery_detail(raw_message, error)
            return f"Gmail SMTP error {code}: {detail[:240]}"
        detail = self._safe_delivery_detail(str(error) or type(error).__name__, error)
        return f"Gmail SMTP error: {detail[:240]}"

    def _safe_delivery_detail(self, raw_detail, error: Exception) -> str:
        detail = raw_detail.decode("utf-8", "replace") if isinstance(raw_detail, bytes) else str(raw_detail)
        sensitive_values = [
            self.settings.gmail_app_password,
            normalize_gmail_app_password(self.settings.gmail_app_password),
            self.settings.gmail_address.strip(),
            self.settings.test_email.strip(),
        ]
        if isinstance(error, smtplib.SMTPRecipientsRefused):
            sensitive_values.extend(str(address) for address in error.recipients)
        for value in sensitive_values:
            if value:
                detail = detail.replace(value, "[redacted]")
        return " ".join(detail.split())


class GmailAppPasswordConfigurationError(ValueError):
    """Safe, actionable configuration error that never includes a password."""
