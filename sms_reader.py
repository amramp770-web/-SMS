import os
import re
import subprocess
import time
from datetime import datetime

from logger_config import get_logger

logger = get_logger(__name__)

_ADB = os.getenv("ADB_PATH", "adb")
_SERIAL = os.getenv("ADB_DEVICE_SERIAL", "").strip()


def _adb_cmd(*args: str) -> list[str]:
    cmd = [_ADB]
    if _SERIAL:
        cmd += ["-s", _SERIAL]
    cmd += list(args)
    return cmd


def check_adb_connection() -> bool:
    try:
        result = subprocess.run(
            _adb_cmd("get-state"),
            capture_output=True,
            text=True,
            timeout=10,
        )
        state = result.stdout.strip()
        if state == "device":
            logger.info("ADB device connected and ready")
            return True
        logger.error("ADB device state: '%s' (expected 'device')", state or result.stderr.strip())
        return False
    except FileNotFoundError:
        raise RuntimeError(
            f"ADB binary not found at '{_ADB}'. "
            "Install Android platform-tools and set ADB_PATH in .env if needed."
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("ADB timed out while checking device state.")


def fetch_raw_sms() -> str:
    logger.info("Fetching SMS inbox via ADB...")
    try:
        result = subprocess.run(
            _adb_cmd(
                "shell", "content", "query",
                "--uri", "content://sms/inbox",
                "--projection", "address,date,body",
            ),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("ADB timed out while fetching SMS messages.")

    if result.returncode != 0:
        raise RuntimeError(
            f"ADB content query failed (exit {result.returncode}): {result.stderr.strip()}"
        )

    logger.info("ADB query completed, received %d characters", len(result.stdout))
    return result.stdout


# ADB output format per line:
#   Row: 0 address=+972501234567, date=1744000000000, body=Hello world
# body may contain commas, so we capture everything after "body=" to end-of-line.
_ROW_RE = re.compile(
    r"Row:\s*\d+\s+address=([^,]+),\s*date=(\d+),\s*body=(.*)",
    re.IGNORECASE,
)


def parse_sms_output(raw: str) -> list[dict]:
    messages = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        m = _ROW_RE.search(line)
        if not m:
            if line.startswith("Row:"):
                logger.warning("Could not parse SMS row: %s", line[:120])
            continue
        address, date_ms_str, body = m.group(1).strip(), m.group(2), m.group(3)
        # ADB encodes literal newlines as \n in output
        body = body.replace("\\n", "\n").strip()
        messages.append(
            {
                "address": address,
                "date_ms": int(date_ms_str),
                "body": body,
                "datetime": datetime.fromtimestamp(int(date_ms_str) / 1000),
            }
        )
    logger.info("Parsed %d total SMS messages from ADB output", len(messages))
    return messages


def filter_last_24h(messages: list[dict]) -> list[dict]:
    cutoff_ms = (time.time() - 86400) * 1000
    recent = [m for m in messages if m["date_ms"] >= cutoff_ms]
    logger.info(
        "Filtered to last 24h: %d/%d messages remain", len(recent), len(messages)
    )
    return recent


def get_recent_sms() -> list[dict]:
    if not check_adb_connection():
        raise RuntimeError(
            "Android device is not connected or not authorized via ADB. "
            "Connect the device, enable USB debugging, and accept the RSA key prompt."
        )
    raw = fetch_raw_sms()
    messages = parse_sms_output(raw)
    return filter_last_24h(messages)
