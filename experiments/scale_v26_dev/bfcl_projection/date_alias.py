"""Overlay explicitly typed/labelled birth dates on an existing prepared BFCL redactor."""
import calendar
from datetime import date
import hashlib
import re

MONTHS = {s.lower(): n for n in range(1, 13)
          for s in (calendar.month_name[n], calendar.month_abbr[n])}
MONTHS["sept"] = 9
MONTH = "(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
DAY = r"\d{1,2}(?:st|nd|rd|th)?"
NUMERIC = r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}"
DATE = rf"(?:{MONTH}\s+{DAY}(?:,\s*|\s+)\d{{4}}|{DAY}\s+(?:of\s+)?{MONTH}(?:,\s*|\s+)\d{{4}}|{NUMERIC})"
LABEL = r"\b(?:date[ _-]+of[ _-]+birth|birth[ _-]*date|birthday|born|d\.?o\.?b\.?)\b"
# Parallel “name and birth date are [name] and [date]” must retain the source order.
# The single, bounded name slot cannot consume another field or sentence.
PERSON_WORD = r"[A-Za-z][A-Za-z'-]*"
PARALLEL = (r"\b(?:full\s+)?name\s+and\s+" + LABEL
            + r"\s+(?:are|were)\s+" + PERSON_WORD
            + r"(?:[ \t]+" + PERSON_WORD + r"){0,3}?[ \t]+and[ \t]+")
SIMPLE = LABEL + r"(?:\s+(?:on|is|was|in|as|of)){0,2}[\s,:=\x22\x27*\x60(–—-]*?"
TEXT = re.compile("(?:" + PARALLEL + "|" + SIMPLE + ")(?P<value>" + DATE + r")(?![\w/-])", re.I)
FIELD = re.compile(r"(?:date[ _-]*of[ _-]*birth|birth[ _-]*date|d\.?o\.?b\.?)", re.I)
SURFACE = re.compile(DATE, re.I)
FAMILY = ('credit_card_list', 'booking_record', 'booking_history')


def normalized(value):
    """Never infer slash order or a missing date component."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    if not SURFACE.fullmatch(value) or not re.search("[A-Za-z]", value):
        return None
    clean = re.sub(r"(?<=\d)(st|nd|rd|th)\b|\bof\b|[.,]", " ", value.lower()).split()
    if len(clean) != 3 or not clean[2].isdigit():
        return None
    month, day = (clean[0], clean[1]) if clean[0] in MONTHS else (clean[1], clean[0])
    if month not in MONTHS or not day.isdigit():
        return None
    try:
        return date(int(clean[2]), MONTHS[month], int(day))
    except ValueError:
        return None


class DateProjector:
    def __init__(self, task, public_user_texts, role):
        self.public = {}
        for text in public_user_texts:
            for m in TEXT.finditer(text):
                val = normalized(m['value'])
                if val is not None and val not in self.public:
                    self.public[val] = f"[birth-public-{len(self.public)+1:02d}]"
        self.private = {}
        self.scope = hashlib.sha256((task + "/" + role).encode()).hexdigest()[:8]
        self.unresolved = 0

    def alias(self, surface):
        val = normalized(surface)
        if val is None:
            self.unresolved += 1
            return f"[birth-unresolved-{self.scope}-{self.unresolved:03d}]", 'unresolved'
        if val in self.public:
            return self.public[val], 'public'
        if val not in self.private:
            self.private[val] = f"[birth-local-{self.scope}-{len(self.private)+1:02d}]"
        return self.private[val], 'local'

    def project(self, redactor, value, key='', *, edits=None, path=()):
        """Return the previous projection with just audited date spans changed."""
        old = redactor.clean(value, key)
        return self._walk(redactor, value, old, key, edits, path)

    def _walk(self, redactor, value, old, key, edits, path):
        if isinstance(value, dict):
            if not isinstance(old, dict):
                raise ValueError('expected a structured projection')
            result = dict(old)
            for k, item in value.items():
                if k == 'long_context':
                    continue
                projected_key = redactor.alias(k) if key in FAMILY and isinstance(item, dict) else redactor.text(k)
                result[projected_key] = self._walk(redactor, item, old[projected_key], k, edits, path+(projected_key,))
            return result
        if isinstance(value, list):
            return [self._walk(redactor, item, old[i], key, edits, path+(i,)) for i, item in enumerate(value)]
        if not isinstance(value, str) or not value.strip():
            return old
        if FIELD.fullmatch(key):
            if not SURFACE.fullmatch(value.strip()):
                return old
            token, binding = self.alias(value)
            if edits is not None:
                edits.append(dict(path=list(path), start=0, end=len(old), replacement=token, form='field', binding=binding))
            return token
        matches = list(TEXT.finditer(value))
        if not matches:
            return old
        # Reapply the old redactor with neutral sentinels. Match its unaffected text
        # byte-for-character against the actual old projection before exporting a patch.
        segments = []
        markers = []
        pos = 0
        for i, m in enumerate(matches):
            marker = "zzbirthslot" + "q"*(i+1) + "zz"
            if marker in value.lower():
                raise ValueError('sentinel collision')
            markers.append(marker)
            segments.extend([value[pos:m.start('value')], marker])
            pos = m.end('value')
        segments.append(value[pos:])
        template = redactor.clean(''.join(segments), key)
        chunks = []
        for marker in markers:
            if template.count(marker) != 1:
                raise ValueError('sentinel projection mismatch')
            left, template = template.split(marker, 1)
            chunks.append(left)
        chunks.append(template)
        pattern = '(.*?)'.join(re.escape(s) for s in chunks)
        aligned = re.fullmatch(pattern, old, re.S)
        if not aligned:
            raise ValueError('non-date characters changed under masking')
        result = [chunks[0]]
        for i, m in enumerate(matches):
            tok, binding = self.alias(m['value'])
            if edits is not None:
                start, end = aligned.span(i+1)
                edits.append(dict(path=list(path), start=start, end=end, replacement=tok, form='label', binding=binding))
            result.extend([tok, chunks[i+1]])
        return ''.join(result)


def wrap_redactor(redactor, public_user_texts, role):
    """Adapter for the prepared v25/v2 Redactor; uses the baseline task identity."""
    overlay = DateProjector(redactor.task, public_user_texts, role)
    class Wrapped:
        def clean(self, value, key=''):
            return overlay.project(redactor, value, key)
        def text(self, value):
            return self.clean(value)
    return Wrapped()
