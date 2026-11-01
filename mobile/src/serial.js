// Serial numbers as scanned or typed — same rules as the server (backend/fieldwork/serials.py).

const LABEL = '(?:GPON\\s*SN|SERIAL(?:\\s*(?:NO|NUMBER))?|SN)';
const PREFIX = new RegExp(`^(?:${LABEL}\\s*[:#.\\-]+\\s*|${LABEL}\\s+|S\\s*/\\s*N\\s*[:#.\\-]*\\s*)`, 'i');

/** Upper-case, without a leading "SN:" style label or spaces. */
export function cleanSerial(raw) {
  return String(raw || '').trim().replace(PREFIX, '').replace(/\s+/g, '').toUpperCase().slice(0, 80);
}

/** Comparison form: drops - : . /, and writes a hex GPON serial with its 4-letter vendor (48575443… → HWTC…). */
export function serialKey(raw) {
  let s = cleanSerial(raw).replace(/[-:./]/g, '');
  const m = /^([0-9A-F]{8})([0-9A-F]{8})$/.exec(s);
  if (m) {
    const vendor = m[1].match(/../g).map((h) => String.fromCharCode(parseInt(h, 16))).join('');
    if (/^[A-Z]{4}$/.test(vendor)) s = vendor + m[2];
  }
  return s;
}

const MAC = /^([0-9A-F]{2}[:-]?){5}[0-9A-F]{2}$/i;

/**
 * Labels carry several barcodes (serial, MAC, part number, EAN). Split what was scanned into candidates
 * and say what each looks like, so the crew taps the serial and not the MAC.
 * Returns [{value, kind, label, score}] best first.
 */
export function candidates(raw) {
  const text = String(raw || '').trim();
  const parts = text.split(/[\n\r;|,]+/).map((p) => p.trim()).filter(Boolean);
  const out = [];
  const add = (value, kind, label, score) => {
    const v = cleanSerial(value);
    if (v.length >= 4 && !out.some((o) => serialKey(o.value) === serialKey(v))) out.push({ value: v, kind, label, score });
  };
  for (const p of parts.length ? parts : [text]) {
    const labelled = /^(GPON\s*SN|S\s*\/\s*N|SN|SERIAL)/i.test(p);
    const tag = /^(MAC|PN|P\/N|EAN|IMEI|BOM)\b/i.exec(p);
    if (tag) {
      const what = /^MAC/i.test(tag[1]) ? 'MAC address' : /^(PN|P\/N|BOM)/i.test(tag[1]) ? 'Part / model number' : tag[1].toUpperCase();
      add(p.replace(/^[^:\s]*[:\s]\s*/, ''), 'other', `${what} — not the serial`, 0);
      continue;
    }
    const v = cleanSerial(p);
    if (MAC.test(v)) add(v, 'mac', 'MAC address — not the serial', 0);
    else if (/^[A-Z]{4}[0-9A-F]{8}$/.test(serialKey(v))) add(v, 'gpon', 'GPON serial', 3);
    else if (/^\d{8,14}$/.test(v)) add(v, 'ean', 'Product barcode (EAN/UPC) — usually not the serial', 1);
    else add(v, 'serial', labelled ? 'Serial (labelled S/N)' : 'Serial / other code', labelled ? 3 : 2);
  }
  return out.sort((a, b) => b.score - a.score);
}
