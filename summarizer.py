import os
import re

import anthropic

from logger_config import get_logger

logger = get_logger(__name__)

_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-4-5")

_SYSTEM_PROMPT = """אתה עוזר אישי חכם. תפקידך לסכם הודעות SMS שהתקבלו במהלך 24 השעות האחרונות.

הנחיות:
- סכם את כל ההודעות בעברית בצורה ברורה ותמציתית
- קבץ הודעות לפי שולח כאשר יש יותר מהודעה אחת מאותו שולח
- סמן בבירור הודעות חשובות: בנקים, משלוחים, קודי OTP, התראות
- עבור קודי OTP — ציין את הקוד בצורה בולטת; שים לב שהם בדרך כלל פגי תוקף
- פרמט את הפלט כ-HTML תקני בלבד (ללא markdown או code fences)
  השתמש ב: h2, h3, p, ul, li, strong, em
- התחל עם כותרת: <h2>סיכום SMS יומי — [תאריך]</h2>
- בסוף הוסף סעיף <h3>נדרשת פעולה</h3> עם פריטים שדורשים מענה, או ציין שאין כאלה
- אל תוסיף ```html או ``` — רק HTML נקי"""


def build_prompt(messages: list[dict]) -> str:
    if not messages:
        return "לא התקבלו הודעות SMS ב-24 השעות האחרונות."

    lines = [f"קיבלת {len(messages)} הודעות SMS ב-24 השעות האחרונות:\n"]
    for msg in messages:
        dt_str = msg["datetime"].strftime("%d/%m/%Y %H:%M")
        lines.append(f"שולח: {msg['address']}")
        lines.append(f"תאריך: {dt_str}")
        lines.append(f"תוכן: {msg['body']}")
        lines.append("---")
    return "\n".join(lines)


def _strip_code_fences(text: str) -> str:
    # Remove leading ```html or ``` and trailing ```
    text = re.sub(r"^```(?:html)?\s*\n?", "", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"\n?```\s*$", "", text.strip())
    return text.strip()


def summarize_messages(messages: list[dict]) -> str:
    prompt = build_prompt(messages)
    logger.info("Sending %d messages to Claude (%s) for summarization...", len(messages), _MODEL)

    try:
        client = anthropic.Anthropic()
        response = client.messages.create(
            model=_MODEL,
            max_tokens=2048,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        summary = response.content[0].text
        summary = _strip_code_fences(summary)
        logger.info(
            "Summarization complete (%d chars, stop_reason=%s)",
            len(summary),
            response.stop_reason,
        )
        return summary

    except anthropic.AuthenticationError as e:
        raise RuntimeError(
            "Claude API authentication failed. Check ANTHROPIC_API_KEY in .env."
        ) from e
    except anthropic.RateLimitError as e:
        raise RuntimeError("Claude API rate limit reached. Try again later.") from e
    except anthropic.APIError as e:
        raise RuntimeError(f"Claude API error: {e}") from e
