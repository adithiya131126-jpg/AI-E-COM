import unittest
import asyncio
import logging
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch
from fastapi import HTTPException
from starlette.requests import Request

from app.campaigns import EmailCampaignManager
from app.config import gmail_app_password_configuration_error, normalize_gmail_app_password
from app.smtp_diagnostics import run_diagnostics


class MemoryStore:
    def __init__(self, rows):
        self.rows = {name: list(items) for name, items in rows.items()}

    def read_collection(self, name):
        return list(self.rows.get(name, []))

    def write_collection(self, name, rows):
        self.rows[name] = list(rows)


def settings(**overrides):
    values = {
        "gmail_address": "",
        "gmail_app_password": "",
        "test_email": "test-inbox@example.test",
        "campaign_test_mode": True,
        "campaign_schedule_hours": 24,
        "campaign_abandoned_hours": 24,
        "campaign_inactive_days": 30,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def sample_store():
    old = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    inactive = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
    return MemoryStore({
        "customers": [
            {"id": "customer-cart", "name": "Cart Person", "email": "cart-person@example.test"},
            {"id": "customer-inactive", "name": "Inactive Person", "email": "inactive@example.test", "last_active_at": inactive},
        ],
        "products": [
            {"id": "p001", "name": "Everyday Tee", "category": "T-shirts", "price": 800, "tags": ["tee"]},
            {"id": "p002", "name": "Court Sneaker", "category": "Sneakers", "price": 2400, "tags": ["shoe"]},
        ],
        "events": [],
        "carts": [{"customer_id": "customer-cart", "product_id": "p001", "quantity": 2, "added_at": old}],
        "campaign_logs": [],
    })


class CampaignTests(unittest.TestCase):
    def test_missing_gmail_credentials_returns_personalized_preview_to_test_address(self):
        store = sample_store()
        manager = EmailCampaignManager(settings(), store)
        result = manager.run_campaign("abandoned_cart")

        self.assertEqual(result["summary"]["preview"], 1)
        self.assertEqual(result["summary"]["sent"], 0)
        preview = result["previews"][0]
        self.assertEqual(preview["recipient"], "test-inbox@example.test")
        self.assertIn("Cart Person", preview["text"])
        self.assertIn("Everyday Tee × 2", preview["text"])
        self.assertIn("Court Sneaker", preview["text"])

    def test_missing_app_password_shows_preview(self):
        manager = EmailCampaignManager(settings(gmail_address="sender@example.test"), sample_store())
        result = manager.run_campaign("abandoned_cart")

        self.assertEqual(result["summary"]["preview"], 1)
        self.assertIn("GMAIL_APP_PASSWORD", result["send_log"][0]["detail"])
        self.assertIn("2-Step Verification", result["send_log"][0]["detail"])

    def test_missing_app_password_has_friendly_configuration_error(self):
        error = gmail_app_password_configuration_error(" \t ")

        self.assertIsNotNone(error)
        self.assertIn("GMAIL_APP_PASSWORD is empty", error)
        self.assertIn("create an App Password", error)

    def test_malformed_app_password_is_previewed_without_exposing_value(self):
        malformed = "local-malformed-secret"
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test", gmail_app_password=malformed,
        ), sample_store())
        result = manager.run_campaign("abandoned_cart")

        self.assertEqual(result["summary"]["preview"], 1)
        detail = result["send_log"][0]["detail"]
        self.assertIn("16-character", detail)
        self.assertIn("create an App Password", detail)
        self.assertNotIn(malformed, detail)
        self.assertFalse(result["email_configured"])

    def test_correctly_formatted_app_password_accepts_grouping_spaces(self):
        grouped = "abcd efgh ijkl mnop"

        self.assertIsNone(gmail_app_password_configuration_error(grouped))
        self.assertEqual(normalize_gmail_app_password(grouped), "abcdefghijklmnop")

    def test_test_mode_never_uses_customer_address_and_deduplicates(self):
        store = sample_store()
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test", gmail_app_password="abcd efgh ijkl mnop",
        ), store)
        recipients = []
        manager._send_email = lambda recipient, _message: recipients.append(recipient)

        first = manager.run_campaign("abandoned_cart")
        second = manager.run_campaign("abandoned_cart")

        self.assertEqual(first["summary"]["sent"], 1)
        self.assertEqual(second["summary"]["skipped"], 1)
        self.assertEqual(recipients, ["test-inbox@example.test"])
        self.assertNotIn("cart-person@example.test", recipients)
        self.assertEqual(store.read_collection("campaign_logs")[0]["status"], "sent")

    def test_earlier_preview_does_not_suppress_delivery(self):
        store = sample_store()
        store.write_collection("campaign_logs", [{
            "campaign_id": "abandoned_cart",
            "customer_id": "customer-cart",
            "status": "preview",
        }])
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test", gmail_app_password="abcd efgh ijkl mnop",
        ), store)
        recipients = []
        manager._send_email = lambda recipient, _message: recipients.append(recipient)

        result = manager.run_campaign("abandoned_cart")

        self.assertEqual(result["summary"]["sent"], 1)
        self.assertEqual(recipients, ["test-inbox@example.test"])

    def test_inactive_campaign_uses_customer_activity_and_recommendations(self):
        store = sample_store()
        manager = EmailCampaignManager(settings(), store)
        result = manager.run_campaign("inactive_customer")

        self.assertEqual(result["candidate_count"], 1)
        preview = result["previews"][0]
        self.assertEqual(preview["customer_name"], "Inactive Person")
        self.assertIn("Inactive Person", preview["text"])
        self.assertIn("Court Sneaker", preview["text"])

    def test_live_mode_uses_customer_address_only_when_explicitly_enabled(self):
        store = sample_store()
        store.write_collection("marketing_consents", [{
            "user_id": "customer-cart", "channel": "email", "consented": True,
        }])
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test", gmail_app_password="abcd efgh ijkl mnop",
            campaign_test_mode=False,
        ), store)
        recipients = []
        manager._send_email = lambda recipient, _message: recipients.append(recipient)

        manager.run_campaign("abandoned_cart")
        self.assertEqual(recipients, ["cart-person@example.test"])

    def test_live_campaign_skips_customer_without_explicit_email_consent(self):
        store = sample_store()
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test", gmail_app_password="abcd efgh ijkl mnop",
            campaign_test_mode=False,
        ), store)
        manager._send_email = Mock()

        result = manager.run_campaign("abandoned_cart")

        manager._send_email.assert_not_called()
        self.assertEqual(result["summary"]["skipped"], 1)
        self.assertIn("consent is not recorded", result["send_log"][0]["detail"])

    def test_gmail_smtp_uses_starttls_credentials_and_test_recipient(self):
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test", gmail_app_password="abcd efgh ijkl mnop",
        ), sample_store())
        smtp = Mock()
        smtp.__enter__ = Mock(return_value=smtp)
        smtp.__exit__ = Mock(return_value=False)
        message = {"subject": "Subject", "text": "Body", "html": "<p>Body</p>"}

        with patch("app.campaigns.smtplib.SMTP", return_value=smtp) as connect:
            manager._send_email("test-inbox@example.test", message)

        connect.assert_called_once_with("smtp.gmail.com", 587, timeout=30)
        self.assertEqual(
            smtp.method_calls[:4],
            [unittest.mock.call.ehlo(), unittest.mock.call.starttls(context=unittest.mock.ANY),
             unittest.mock.call.ehlo(), unittest.mock.call.login("sender@example.test", "abcdefghijklmnop")],
        )
        smtp.starttls.assert_called_once_with(context=unittest.mock.ANY)
        tls_context = smtp.starttls.call_args.kwargs["context"]
        self.assertIsInstance(tls_context, ssl.SSLContext)
        self.assertTrue(tls_context.check_hostname)
        self.assertEqual(tls_context.verify_mode, ssl.CERT_REQUIRED)
        smtp.login.assert_called_once_with("sender@example.test", "abcdefghijklmnop")
        email = smtp.send_message.call_args.args[0]
        self.assertEqual(email["To"], "test-inbox@example.test")
        self.assertEqual(email["Subject"], "Subject")
        self.assertIn("Body", email.get_body(preferencelist=("plain",)).get_content())
        self.assertTrue(email.get_body(preferencelist=("html",)).get_content().startswith("<p>Body</p>"))

    def test_smtp_diagnostics_identify_failure_stage_without_secrets(self):
        password = "a1b2c3d4e5f6g7h8"
        sender = "sender@example.test"
        recipient = "test-inbox@example.test"
        message = {"subject": "private subject", "text": "private body", "html": "<p>private body</p>"}
        manager = EmailCampaignManager(settings(
            gmail_address=sender, gmail_app_password=password,
        ), sample_store())

        stages = (
            ("SMTP connection", "connect"),
            ("initial EHLO", "ehlo1"),
            ("STARTTLS handshake", "starttls"),
            ("second EHLO", "ehlo2"),
            ("Gmail authentication", "login"),
            ("sending message", "send_message"),
        )
        for expected_stage, failing_operation in stages:
            with self.subTest(stage=expected_stage):
                smtp = Mock()
                smtp.__enter__ = Mock(return_value=smtp)
                smtp.__exit__ = Mock(return_value=False)
                smtp.ehlo.side_effect = [None, None]
                smtp.login.return_value = (235, b"authenticated")
                smtp.starttls.return_value = (220, b"ready")
                error = OSError(
                    f"failure containing {password} {sender} {recipient} "
                    f"{message['subject']} {message['text']}"
                )
                if failing_operation == "connect":
                    smtp_factory = Mock(side_effect=error)
                else:
                    smtp_factory = Mock(return_value=smtp)
                    if failing_operation == "ehlo1":
                        smtp.ehlo.side_effect = error
                    elif failing_operation == "starttls":
                        smtp.starttls.side_effect = error
                    elif failing_operation == "ehlo2":
                        smtp.ehlo.side_effect = [None, error]
                    elif failing_operation == "login":
                        smtp.login.side_effect = error
                    else:
                        smtp.send_message.side_effect = error

                with patch("app.campaigns.smtplib.SMTP", smtp_factory):
                    with self.assertLogs("app.campaigns", level=logging.ERROR) as captured:
                        with self.assertRaises(OSError):
                            manager._send_email(recipient, message)

                diagnostic = "\n".join(captured.output)
                self.assertIn(f"stage={expected_stage}", diagnostic)
                self.assertIn("exception_type=OSError", diagnostic)
                self.assertNotIn(password, diagnostic)
                self.assertNotIn(sender, diagnostic)
                self.assertNotIn(recipient, diagnostic)
                self.assertNotIn(message["subject"], diagnostic)
                self.assertNotIn(message["text"], diagnostic)

    def test_safe_smtp_diagnostic_checks_both_tls_modes_without_auth_or_send(self):
        tls_socket = Mock()
        tls_socket.__enter__ = Mock(return_value=tls_socket)
        tls_socket.__exit__ = Mock(return_value=False)
        context = Mock()
        context.wrap_socket.return_value = tls_socket
        smtp465 = Mock()
        smtp465.ehlo.return_value = (250, b"ok")
        smtp587 = Mock()
        smtp587.ehlo.return_value = (250, b"ok")
        smtp587.starttls.return_value = (220, b"ready")
        raw_socket = Mock()
        raw_socket.__enter__ = Mock(return_value=raw_socket)
        raw_socket.__exit__ = Mock(return_value=False)

        with (
            patch("app.smtp_diagnostics.socket.getaddrinfo", return_value=[("resolved",)]),
            patch("app.smtp_diagnostics.socket.create_connection", return_value=raw_socket),
            patch("app.smtp_diagnostics.ssl.create_default_context", return_value=context),
            patch("app.smtp_diagnostics.smtplib.SMTP_SSL", return_value=smtp465) as ssl_smtp,
            patch("app.smtp_diagnostics.smtplib.SMTP", return_value=smtp587) as plain_smtp,
        ):
            output = run_diagnostics()

        for stage in (
            "DNS resolution", "TCP smtp.gmail.com:465", "TLS handshake smtp.gmail.com:465",
            "SMTP greeting smtp.gmail.com:465", "EHLO smtp.gmail.com:465",
            "TCP smtp.gmail.com:587", "SMTP greeting smtp.gmail.com:587",
            "initial EHLO smtp.gmail.com:587", "STARTTLS handshake smtp.gmail.com:587",
            "second EHLO smtp.gmail.com:587",
        ):
            self.assertIn(f"PASS {stage}", output)
        ssl_smtp.assert_called_once_with(
            "smtp.gmail.com", 465, timeout=12, context=context,
        )
        plain_smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=12)
        smtp465.login.assert_not_called()
        smtp465.send_message.assert_not_called()
        smtp587.login.assert_not_called()
        smtp587.send_message.assert_not_called()

    def test_safe_smtp_diagnostic_reports_starttls_close(self):
        tls_socket = Mock()
        tls_socket.__enter__ = Mock(return_value=tls_socket)
        tls_socket.__exit__ = Mock(return_value=False)
        context = Mock()
        context.wrap_socket.return_value = tls_socket
        smtp465 = Mock()
        smtp465.ehlo.return_value = (250, b"ok")
        smtp587 = Mock()
        smtp587.ehlo.return_value = (250, b"ok")
        smtp587.starttls.side_effect = OSError("Connection unexpectedly closed")
        raw_socket = Mock()
        raw_socket.__enter__ = Mock(return_value=raw_socket)
        raw_socket.__exit__ = Mock(return_value=False)

        with (
            patch("app.smtp_diagnostics.socket.getaddrinfo", return_value=[("resolved",)]),
            patch("app.smtp_diagnostics.socket.create_connection", return_value=raw_socket),
            patch("app.smtp_diagnostics.ssl.create_default_context", return_value=context),
            patch("app.smtp_diagnostics.smtplib.SMTP_SSL", return_value=smtp465),
            patch("app.smtp_diagnostics.smtplib.SMTP", return_value=smtp587),
        ):
            output = run_diagnostics()

        self.assertIn(
            "FAIL STARTTLS handshake smtp.gmail.com:587: OSError: Connection unexpectedly closed",
            output,
        )
        self.assertFalse(any(line.startswith("PASS second EHLO smtp.gmail.com:587") for line in output))
        smtp587.login.assert_not_called()
        smtp587.send_message.assert_not_called()

    def test_test_email_button_targets_test_email_only(self):
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test", gmail_app_password="abcd efgh ijkl mnop",
        ), sample_store())
        recipients = []
        manager._send_email = lambda recipient, _message: recipients.append(recipient)

        result = manager.send_test_email()

        self.assertEqual(result["status"], "sent")
        self.assertEqual(recipients, ["test-inbox@example.test"])

    def test_manual_test_email_sends_one_message_to_exact_valid_gmail_recipient(self):
        store = sample_store()
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test",
            gmail_app_password="abcd efgh ijkl mnop",
            campaign_test_mode=True,
        ), store)
        recipients = []
        manager._send_email = lambda recipient, _message: recipients.append(recipient)

        result = manager.send_manual_test_email(" client+order@gmail.com ")

        self.assertEqual(result["status"], "sent")
        self.assertEqual(result["recipient"], "client+order@gmail.com")
        self.assertEqual(result["test_mode"], True)
        self.assertEqual(recipients, ["client+order@gmail.com"])
        self.assertEqual(len(store.read_collection("campaign_logs")), 1)
        self.assertEqual(len(store.read_collection("carts")), 1)

    def test_manual_test_email_rejects_invalid_recipient_without_sending(self):
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test",
            gmail_app_password="abcd efgh ijkl mnop",
            campaign_test_mode=True,
        ), sample_store())
        manager._send_email = Mock()

        with self.assertRaisesRegex(ValueError, "valid Gmail address"):
            manager.send_manual_test_email("client@example.com")

        manager._send_email.assert_not_called()

    def test_manual_test_email_requires_test_mode(self):
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test",
            gmail_app_password="abcd efgh ijkl mnop",
            campaign_test_mode=False,
        ), sample_store())
        manager._send_email = Mock()

        with self.assertRaisesRegex(RuntimeError, "CAMPAIGN_TEST_MODE=true"):
            manager.send_manual_test_email("client@gmail.com")

        manager._send_email.assert_not_called()

    def test_manual_test_email_reports_delivery_failure_without_exposing_credentials(self):
        sender = "sender@example.test"
        password = "abcdefghijklmnop"
        manager = EmailCampaignManager(settings(
            gmail_address=sender,
            gmail_app_password="abcd efgh ijkl mnop",
            campaign_test_mode=True,
        ), sample_store())
        manager._send_email = Mock(side_effect=smtplib.SMTPAuthenticationError(
            535, f"rejected {sender} {password}".encode(),
        ))

        result = manager.send_manual_test_email("client@gmail.com")

        self.assertEqual(result["status"], "failed")
        self.assertIn("Gmail SMTP authentication error 535", result["detail"])
        self.assertNotIn(sender, result["detail"])
        self.assertNotIn(password, result["detail"])
        self.assertEqual(result["recipient"], "client@gmail.com")
        self.assertEqual(len(manager.store.read_collection("campaign_logs")), 1)

    def test_manual_email_endpoint_rejects_missing_or_nonlocal_origin(self):
        from app import main

        for origin in (None, "https://untrusted.example"):
            with self.subTest(origin=origin):
                with self.assertRaises(HTTPException) as unauthorized:
                    main.require_local_admin_origin(origin)
                self.assertEqual(unauthorized.exception.status_code, 403)
        main.require_local_admin_origin("http://localhost:5173")

    def test_production_manual_email_requires_matching_https_origin(self):
        from app import main

        request = Request({
            "type": "http", "http_version": "1.1", "method": "POST", "scheme": "https",
            "path": "/api/admin/campaigns/manual-test-email", "raw_path": b"/api/admin/campaigns/manual-test-email",
            "query_string": b"", "headers": [(b"host", b"shop.example.test")],
            "client": ("172.20.0.2", 50000), "server": ("backend", 8000),
        })
        with patch.object(main.settings, "app_env", "production"):
            main.require_local_admin_origin("https://shop.example.test", request)
            with self.assertRaises(HTTPException) as rejected:
                main.require_local_admin_origin("https://attacker.example", request)
            self.assertEqual(rejected.exception.status_code, 403)

    def test_manual_email_endpoint_sends_only_to_entered_recipient_from_local_admin(self):
        from app import main

        previous = main.campaign_manager
        manager = EmailCampaignManager(settings(
            gmail_address="sender@example.test",
            gmail_app_password="abcd efgh ijkl mnop",
            campaign_test_mode=True,
        ), sample_store())
        recipients = []
        manager._send_email = lambda recipient, _message: recipients.append(recipient)
        main.campaign_manager = manager
        try:
            result = main.send_manual_admin_test_email(
                body=main.ManualTestEmailRequest(recipient="client@gmail.com"),
                origin="http://localhost:5173",
                http_request=Request({
                    "type": "http", "http_version": "1.1", "method": "POST", "scheme": "http",
                    "path": "/api/admin/campaigns/manual-test-email", "raw_path": b"/api/admin/campaigns/manual-test-email",
                    "query_string": b"", "headers": [(b"host", b"localhost:8000")],
                    "client": ("127.0.0.1", 50000), "server": ("localhost", 8000),
                }),
            )
        finally:
            main.campaign_manager = previous

        self.assertEqual(result["status"], "sent")
        self.assertEqual(recipients, ["client@gmail.com"])

    def test_smtp_error_message_is_preserved_for_dashboard(self):
        manager = EmailCampaignManager(settings(), sample_store())
        error = smtplib.SMTPAuthenticationError(535, b"5.7.8 invalid app password")

        detail = manager._delivery_error(error)

        self.assertIn("535", detail)
        self.assertIn("5.7.8 invalid app password", detail)

    def test_dashboard_smtp_error_redacts_configured_credentials(self):
        password = "abcdefghijklmnop"
        sender = "sender@example.test"
        manager = EmailCampaignManager(settings(
            gmail_address=sender,
            gmail_app_password="abcd efgh ijkl mnop",
            test_email="test-inbox@example.test",
        ), sample_store())
        error = smtplib.SMTPAuthenticationError(
            535, f"rejected {password} {sender} test-inbox@example.test".encode(),
        )

        detail = manager._delivery_error(error)

        self.assertIn("535", detail)
        self.assertNotIn(password, detail)
        self.assertNotIn("abcd efgh ijkl mnop", detail)
        self.assertNotIn(sender, detail)
        self.assertNotIn("test-inbox@example.test", detail)

    def test_unknown_campaign_is_rejected(self):
        manager = EmailCampaignManager(settings(), sample_store())
        with self.assertRaises(ValueError):
            manager.run_campaign("all_customers")

    def test_admin_campaign_handlers_return_preview_and_send_log(self):
        from app import main

        previous = main.campaign_manager
        main.campaign_manager = EmailCampaignManager(settings(), sample_store())
        try:
            overview = main.admin_campaigns()
            result = main.run_admin_campaign("abandoned_cart")
            test_result = main.send_admin_test_email()
        finally:
            main.campaign_manager = previous

        self.assertTrue(overview["test_mode"])
        self.assertEqual(len(overview["campaigns"]), 2)
        self.assertEqual(result["summary"]["preview"], 1)
        self.assertEqual(result["send_log"][0]["status"], "preview")
        self.assertEqual(test_result["status"], "preview")

    def test_scheduler_registers_both_daily_campaigns(self):
        from app.main import app, campaign_scheduler, lifespan

        async def check_lifespan():
            async with lifespan(app):
                self.assertTrue(campaign_scheduler.running)
                self.assertEqual(
                    {job.id for job in campaign_scheduler.get_jobs()},
                    {"email-campaign-abandoned_cart", "email-campaign-inactive_customer"},
                )
                self.assertTrue(all(
                    job.next_run_time > datetime.now(timezone.utc) + timedelta(hours=23)
                    for job in campaign_scheduler.get_jobs()
                ))

        asyncio.run(check_lifespan())
        self.assertFalse(campaign_scheduler.running)


if __name__ == "__main__":
    unittest.main()
