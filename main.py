#!/usr/bin/env python3
"""
SMS Summary Agent
-----------------
Reads SMS messages from an Android device via ADB, summarizes them using
Claude, and emails the summary. Runs automatically every day at 08:00.

Usage:
    python main.py           # Start scheduler (runs daily at RUN_TIME)
    python main.py --now     # Run the job immediately (for testing)
"""

import datetime
import os
import sys
import time

import schedule
from dotenv import load_dotenv

import email_sender
import sms_reader
import summarizer
from logger_config import get_logger, setup_logging

load_dotenv()
setup_logging()
logger = get_logger(__name__)

_LOCK_FILE = os.path.join(os.path.dirname(__file__), ".last_run")
_REQUIRED_ENV_VARS = [
    "ANTHROPIC_API_KEY",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USER",
    "SMTP_APP_PASSWORD",
    "EMAIL_FROM",
    "EMAIL_TO",
]


def _already_ran_today() -> bool:
    if not os.path.exists(_LOCK_FILE):
        return False
    try:
        with open(_LOCK_FILE) as f:
            stored = f.read().strip()
        return stored == datetime.date.today().isoformat()
    except OSError:
        return False


def _mark_ran_today() -> None:
    with open(_LOCK_FILE, "w") as f:
        f.write(datetime.date.today().isoformat())


def _send_fallback_email(error_msg: str) -> None:
    """Send an error notification email when the main job fails."""
    try:
        html = (
            f"<h2>שגיאה בסוכן SMS</h2>"
            f"<p>הסוכן נתקל בשגיאה ולא הצליח לסכם את ההודעות:</p>"
            f"<pre style='background:#fee;padding:12px;border-radius:4px'>{error_msg}</pre>"
        )
        body = email_sender.render_email_body(html, 0)
        email_sender.send_email(body, subject="שגיאה — סוכן SMS")
    except Exception as e:
        logger.error("Failed to send fallback error email: %s", e)


def run_daily_job() -> None:
    logger.info("=== SMS Summary Job started ===")

    if _already_ran_today():
        logger.info("Job already ran today — skipping.")
        return

    messages = []
    summary_html = ""

    # Step 1: Read SMS via ADB
    try:
        messages = sms_reader.get_recent_sms()
        logger.info("Retrieved %d SMS messages from device", len(messages))
    except RuntimeError as e:
        logger.error("Failed to read SMS via ADB: %s", e)
        _send_fallback_email(str(e))
        return

    # Step 2: Summarize with Claude
    try:
        summary_html = summarizer.summarize_messages(messages)
    except RuntimeError as e:
        logger.error("Failed to summarize messages: %s", e)
        _send_fallback_email(str(e))
        return

    # Step 3: Render and send email
    try:
        html_body = email_sender.render_email_body(summary_html, len(messages))
        email_sender.send_email(html_body)
    except (RuntimeError, KeyError) as e:
        logger.error("Failed to send email: %s", e)
        return

    _mark_ran_today()
    logger.info("=== SMS Summary Job completed successfully ===")


def _validate_env() -> None:
    missing = [v for v in _REQUIRED_ENV_VARS if not os.getenv(v)]
    if missing:
        logger.error("Missing required environment variables: %s", missing)
        logger.error("Copy .env.example to .env and fill in the values.")
        sys.exit(1)


if __name__ == "__main__":
    _validate_env()

    run_time = os.getenv("RUN_TIME", "08:00")

    if "--now" in sys.argv:
        logger.info("Running immediately (--now flag)")
        run_daily_job()
    else:
        schedule.every().day.at(run_time).do(run_daily_job)
        logger.info("SMS Summary Agent started — scheduled daily at %s", run_time)
        logger.info("Tip: run with --now to test immediately without waiting.")

        while True:
            schedule.run_pending()
            time.sleep(60)
