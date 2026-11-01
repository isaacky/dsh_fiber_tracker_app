"""SMS sending. Backends (settings.SMS_BACKEND):

- "console"        — prints the message in the runserver terminal (development default)
- "africastalking" — Africa's Talking bulk SMS API (set AT_USERNAME, AT_API_KEY, optional AT_SENDER_ID;
                     AT_SANDBOX=1 uses the sandbox)
- "disabled"       — SMS deliveries are recorded as not sent
"""
import logging
import re

import requests
from django.conf import settings

log = logging.getLogger("notifications.sms")

AT_LIVE = "https://api.africastalking.com/version1/messaging"
AT_SANDBOX = "https://api.sandbox.africastalking.com/version1/messaging"


class SmsError(Exception):
    pass


def normalise_phone(raw):
    """Kenyan numbers to +254XXXXXXXXX; other numbers must already be international (+...). None if invalid."""
    if not raw:
        return None
    s = re.sub(r"[\s\-().]", "", str(raw))
    if s.startswith("00"):
        s = "+" + s[2:]
    if re.fullmatch(r"0[17]\d{8}", s):
        s = "+254" + s[1:]
    elif re.fullmatch(r"254[17]\d{8}", s):
        s = "+" + s
    elif re.fullmatch(r"[17]\d{8}", s):
        s = "+254" + s
    return s if re.fullmatch(r"\+\d{9,15}", s) else None


def send_sms(phone, text):
    """Send one SMS. Returns a provider reference. Raises SmsError on failure."""
    backend = getattr(settings, "SMS_BACKEND", "console")
    if backend == "disabled":
        raise SmsError("SMS is switched off (SMS_BACKEND=disabled).")
    if backend == "console":
        print(f"\n----- SMS to {phone} -----\n{text}\n--------------------------\n", flush=True)
        return "console"
    if backend == "africastalking":
        return _africastalking(phone, text)
    raise SmsError(f"Unknown SMS_BACKEND '{backend}'.")


def _africastalking(phone, text):
    username, key = settings.AT_USERNAME, settings.AT_API_KEY
    if not username or not key:
        raise SmsError("Africa's Talking is not configured (AT_USERNAME / AT_API_KEY).")
    data = {"username": username, "to": phone, "message": text}
    if settings.AT_SENDER_ID:
        data["from"] = settings.AT_SENDER_ID
    url = AT_SANDBOX if settings.AT_SANDBOX else AT_LIVE
    try:
        r = requests.post(url, data=data, timeout=15,
                          headers={"apiKey": key, "Accept": "application/json"})
    except requests.RequestException as e:
        raise SmsError(f"Could not reach Africa's Talking: {e}") from e
    if r.status_code >= 400:
        raise SmsError(f"Africa's Talking HTTP {r.status_code}: {r.text[:200]}")
    try:
        recipients = r.json()["SMSMessageData"]["Recipients"]
    except (ValueError, KeyError, TypeError) as e:
        raise SmsError(f"Unexpected reply from Africa's Talking: {r.text[:200]}") from e
    if not recipients:
        raise SmsError(f"Africa's Talking did not accept the message: {r.text[:200]}")
    rec = recipients[0]
    if str(rec.get("status", "")).lower() != "success":
        raise SmsError(f"Africa's Talking: {rec.get('status')} ({rec.get('statusCode')})")
    return str(rec.get("messageId", ""))[:120]
