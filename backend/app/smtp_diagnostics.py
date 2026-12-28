"""No-auth, no-send Gmail SMTP connectivity diagnostics.

Run with ``python -m app.smtp_diagnostics`` from the backend directory.
This module never reads application settings or sends a message.
"""

import smtplib
import socket
import ssl


def _probe(label: str, action, output: list[str]) -> bool:
    try:
        action()
    except Exception as error:
        detail = " ".join((str(error) or "no detail").split())[:160]
        output.append(f"FAIL {label}: {type(error).__name__}: {detail}")
        return False
    output.append(f"PASS {label}")
    return True


def run_diagnostics(host: str = "smtp.gmail.com", timeout: int = 12) -> list[str]:
    """Check DNS, TCP, TLS and SMTP greeting/EHLO without authentication."""
    output: list[str] = []
    resolved: list[tuple] = []
    if not _probe(
        "DNS resolution",
        lambda: resolved.extend(socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)),
        output,
    ):
        return output

    for port in (465, 587):
        if not _probe(
            f"TCP {host}:{port}",
            lambda port=port: _tcp_connect(host, port, timeout),
            output,
        ):
            continue

        if port == 465:
            context = ssl.create_default_context()

            def tls_handshake():
                raw_socket = socket.create_connection((host, port), timeout=timeout)
                try:
                    with context.wrap_socket(raw_socket, server_hostname=host):
                        pass
                except Exception:
                    raw_socket.close()
                    raise

            if not _probe(f"TLS handshake {host}:{port}", tls_handshake, output):
                continue
            smtp = None
            try:
                smtp = smtplib.SMTP_SSL(host, port, timeout=timeout, context=context)
                output.append(f"PASS SMTP greeting {host}:{port}")
                if not _probe(f"EHLO {host}:{port}", smtp.ehlo, output):
                    continue
            except Exception as error:
                _append_failure(f"SMTP greeting {host}:{port}", error, output)
            finally:
                if smtp is not None:
                    smtp.close()
            continue

        smtp = None
        try:
            smtp = smtplib.SMTP(host, port, timeout=timeout)
            output.append(f"PASS SMTP greeting {host}:{port}")
            if not _probe(f"initial EHLO {host}:{port}", smtp.ehlo, output):
                continue
            context = ssl.create_default_context()
            if not _probe(
                f"STARTTLS handshake {host}:{port}",
                lambda: smtp.starttls(context=context),
                output,
            ):
                continue
            _probe(f"second EHLO {host}:{port}", smtp.ehlo, output)
        except Exception as error:
            _append_failure(f"SMTP greeting {host}:{port}", error, output)
        finally:
            if smtp is not None:
                smtp.close()

    return output


def _tcp_connect(host: str, port: int, timeout: int) -> None:
    with socket.create_connection((host, port), timeout=timeout):
        pass


def _append_failure(label: str, error: Exception, output: list[str]) -> None:
    detail = " ".join((str(error) or "no detail").split())[:160]
    output.append(f"FAIL {label}: {type(error).__name__}: {detail}")


if __name__ == "__main__":
    for line in run_diagnostics():
        print(line)
