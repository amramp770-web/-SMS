import os
import smtplib
from datetime import datetime
from email import encoders
from email.header import Header
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from logger_config import get_logger

logger = get_logger(__name__)

_TEMPLATE_DIR = Path(__file__).parent
_TEMPLATE_NAME = "email_template.html"


def render_email_body(summary_html: str, message_count: int) -> str:
    env = Environment(loader=FileSystemLoader(str(_TEMPLATE_DIR)))
    template = env.get_template(_TEMPLATE_NAME)
    generation_time = datetime.now().strftime("%d/%m/%Y %H:%M")
    return template.render(
        summary_html=summary_html,
        generation_time=generation_time,
        message_count=message_count,
    )


def send_email(html_body: str, subject: str | None = None) -> None:
    host = os.environ["SMTP_HOST"]
    port = int(os.environ["SMTP_PORT"])
    user = os.environ["SMTP_USER"]
    app_password = os.environ["SMTP_APP_PASSWORD"]
    email_from = os.environ["EMAIL_FROM"]
    email_to = os.environ["EMAIL_TO"]
    email_subject = subject or os.environ.get("EMAIL_SUBJECT", "סיכום SMS יומי")

    msg = MIMEMultipart("alternative")
    msg["From"] = email_from
    msg["To"] = email_to
    msg["Subject"] = Header(email_subject, "utf-8")

    plain_text = "פתח את המייל בקורא HTML לצפייה בסיכום."
    msg.attach(MIMEText(plain_text, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    logger.info("Sending email to %s via %s:%d ...", email_to, host, port)
    try:
        with smtplib.SMTP(host, port, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(user, app_password)
            smtp.sendmail(email_from, email_to, msg.as_string())
        logger.info("Email sent successfully to %s", email_to)
    except smtplib.SMTPAuthenticationError as e:
        raise RuntimeError(
            "SMTP authentication failed. Check SMTP_USER and SMTP_APP_PASSWORD in .env. "
            "Make sure you're using a Gmail App Password, not your regular password."
        ) from e
    except smtplib.SMTPException as e:
        raise RuntimeError(f"SMTP error while sending email: {e}") from e
    except OSError as e:
        raise RuntimeError(f"Network error while connecting to SMTP server: {e}") from e
