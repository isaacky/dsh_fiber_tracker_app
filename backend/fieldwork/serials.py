"""Serial numbers as scanned or typed, made comparable.

Labels and scanners give the same unit's serial in different shapes:
  "S/N: hwtc 1a2b3c4d", "SN:HWTC1A2B3C4D", "48575443 1A2B3C4D" (GPON serial in hex) …
`clean_serial` tidies what is stored; `serial_key` is what we compare on.
"""
import re

_LABEL = r"(?:GPON\s*SN|SERIAL(?:\s*(?:NO|NUMBER))?|SN)"
# "SN:", "SN ", "Serial No.", "S/N" … — but not the "SN" at the start of a serial like SNAKE123
_PREFIX = re.compile(rf"^(?:{_LABEL}\s*[:#.\-]+\s*|{_LABEL}\s+|S\s*/\s*N\s*[:#.\-]*\s*)", re.I)
_GPON_HEX = re.compile(r"^([0-9A-F]{8})([0-9A-F]{8})$")


def clean_serial(raw):
    """Upper-case, without a leading 'SN:' style label or spaces."""
    s = str(raw or "").strip()
    s = _PREFIX.sub("", s)
    return re.sub(r"\s+", "", s).upper()[:80]


def serial_key(raw):
    """Comparison form: also drops dashes/colons, and writes a hex GPON serial with its 4-letter vendor code
    (48575443… → HWTC…), so both ways of printing a GPON ONU serial match."""
    s = re.sub(r"[-:./]", "", clean_serial(raw))
    m = _GPON_HEX.match(s)
    if m:
        try:
            vendor = bytes.fromhex(m.group(1)).decode("ascii")
        except (ValueError, UnicodeDecodeError):
            vendor = ""
        if re.fullmatch(r"[A-Z]{4}", vendor):
            s = vendor + m.group(2)
    return s
