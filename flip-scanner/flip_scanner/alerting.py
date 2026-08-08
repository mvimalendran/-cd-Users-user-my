"""
SMTP email alerts. One batched summary email per scan run covering every
new high-confidence (>=20% margin) hit - never one email per listing.
"""

import logging
import smtplib
from email.mime.text import MIMEText
from typing import Any, Dict, List

from .config import Config

logger = logging.getLogger("flip_scanner.alerting")


def _format_hit_line(hit: Dict[str, Any]) -> str:
    return (
        f"- {hit['title']}\n"
        f"    Listing price:  ${hit['listing_price']:.2f}\n"
        f"    Market value:   ${hit['market_price']:.2f}\n"
        f"    Net margin:     {hit['margin_pct']:.1f}%\n"
        f"    Link:           {hit['listing_url']}"
    )


def build_summary_email(hits: List[Dict[str, Any]]) -> str:
    lines = [f"flip-scanner found {len(hits)} new high-confidence deal(s):", ""]
    for hit in hits:
        lines.append(_format_hit_line(hit))
        lines.append("")
    return "\n".join(lines)


def send_alert_email(config: Config, hits: List[Dict[str, Any]]) -> bool:
    """
    Send one batched summary email for `hits`. No-op (and returns False) if
    there are no hits or SMTP isn't fully configured. Returns True on a
    successful send.
    """
    if not hits:
        logger.info("No new high-confidence hits - skipping email.")
        return False

    if not (config.smtp_user and config.smtp_pass and config.alert_to_email):
        logger.warning(
            "SMTP_USER / SMTP_PASS / ALERT_TO_EMAIL not fully set in .env - skipping email alert."
        )
        return False

    body = build_summary_email(hits)
    msg = MIMEText(body)
    msg["Subject"] = f"flip-scanner: {len(hits)} new deal(s) found"
    msg["From"] = config.smtp_user
    msg["To"] = config.alert_to_email

    try:
        with smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=20) as server:
            server.starttls()
            server.login(config.smtp_user, config.smtp_pass)
            server.sendmail(config.smtp_user, [config.alert_to_email], msg.as_string())
        logger.info("Sent alert email for %d hit(s) to %s", len(hits), config.alert_to_email)
        return True
    except smtplib.SMTPException as exc:
        logger.error("Failed to send alert email: %s", exc)
        return False
