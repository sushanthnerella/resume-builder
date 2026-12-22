"""No-fabrication checks: LLM output is filtered against the profile.

Word-level rules, no LLM. They catch unsupported numbers, tools, skills and status claims, and text
that shares little wording with its source. They cannot judge meaning, so notes are shown to the user.
"""
import re

NUM = re.compile(r"\d[\d,.]*")
NUMBER_WORDS = {w: str(n) for n, w in enumerate(
    "two three four five six seven eight nine ten eleven twelve".split(), start=2)}
MIN_OVERLAP = 0.4  # share of a claim's content words that must appear in its source

# A claim of one of these kinds needs the same kind of claim in the source.
CLAIM_KINDS = {
    "leadership": r"led|managed|manager|mentored|supervised|headed|directed|spearheaded|oversaw|team of|lead (?:engineer|developer)",
    "seniority": r"senior|principal|expert|seasoned|veteran",
    "award": r"award\w*|won|winner|prize",
    "certification": r"certified|certifications?|accredited",
    "publication": r"patent\w*|published|publications?",
    "degree": r"ph\.?d|doctorate|master'?s|mba",
    "scale": r"dozens|hundreds|thousands|millions?|billions?",
    "multiplier": r"doubled|tripled|quadrupled|halved",
}
CLAIM_KINDS = {k: re.compile(rf"\b(?:{v})\b", re.I) for k, v in CLAIM_KINDS.items()}

ALIASES = [("rag", "retrieval augmented generation"), ("llm", "large language model"),
           ("nlp", "natural language processing"), ("ml", "machine learning"),
           ("ai", "artificial intelligence"), ("genai", "generative ai"),
           ("ocr", "optical character recognition"), ("asr", "automatic speech recognition"),
           ("emr", "electronic medical record"), ("rbac", "role based access control"),
           ("postgresql", "postgres"), ("aws", "amazon web services")]
STOP = set("""a an and are as at be been by can for from has have i in into is it its my of on or our that the their
them these this those through to using via was were which while will with within across we you your more also both
used use over per each including""".split())

FIRST_PERSON = re.compile(r"\b(?:I|my|me|we|our)\b|\bI['’]", re.I)
# "I built ...", "my experience ...": a statement about the past rather than about motivation.
PAST_CLAIM = re.compile(
    r"\bI(?:['’]ve| have| had)?(?: \w+ly| also)? (?:architected|automated|built|created|cut|delivered|deployed|designed|"
    r"developed|drove|engineered|founded|grew|headed|implemented|improved|increased|launched|led|managed|"
    r"mentored|migrated|optimi[sz]ed|owned|ran|reduced|scaled|shipped|used|won|worked|wrote)\b"
    r"|\bmy (?:\w+ )?(?:background|career|expertise|experience|track record|work)\b", re.I)
ABBREV = re.compile(r"\b(?:Pvt|Ltd|Inc|Co|Corp|Mr|Ms|Mrs|Dr|St|vs|e\.g|i\.e|B\.E|B\.Tech)\.$")
GREETING_WORDS = set("dear hello hi hiring team manager recruiter recruiting committee sir madam or and the".split())


def _nums(s: str) -> set[str]:
    """Numbers in s; percentages keep their sign so '30 users' does not support '30%'."""
    s = re.sub(r"\s*(?:percent|per cent)\b", "%", s or "", flags=re.I)
    s = re.sub(r"(\d)\s*(?:-+|–|—|to)\s*(\d[\d,.]*\s*%)", r"\1% \2", s)
    s = re.sub(r"\b(" + "|".join(NUMBER_WORDS) + r")\b", lambda m: NUMBER_WORDS[m[1].lower()], s, flags=re.I)
    out = set()
    for m in NUM.finditer(s):
        pct = "%" if s[m.end():].lstrip().startswith("%") else ""
        out.add(m[0].rstrip(".,").replace(",", "") + pct)
    return out


def _word(w: str) -> str:
    w = w.lower().strip(".")
    return w[:-1] if len(w) > 2 and w.endswith("s") and not w.endswith("ss") else w


def _words(s: str) -> list[str]:
    return [w for w in (_word(x) for x in re.findall(r"[^\W_][\w+#.]*", s.replace("**", ""))) if w]


def _phrase(s: str) -> str:
    return f" {' '.join(_words(s))} "


class _Source:
    """Text a claim may draw on."""

    def __init__(self, *parts: str):
        self.text = " ".join(p for p in parts if p).replace("**", "")
        self.phrase = _phrase(self.text)
        for a, b in ALIASES:
            if _phrase(a) in self.phrase or _phrase(b) in self.phrase:
                self.phrase += f"{_phrase(a)}{_phrase(b)}"
        self.words = set(self.phrase.split())
        self.stems = {w[:5] for w in self.words}
        self.nums = _nums(self.text)

    def knows(self, term: str) -> bool:
        return _phrase(term) in self.phrase or all(w in self.words for w in _words(term))


def _named_terms(text: str) -> list[str]:
    """Words that look like names: Kafka, AWS, gRPC, C++. Skips a plain capital at a sentence start."""
    out = []
    for m in re.finditer(r"[^\W_][\w+#.]*", text):
        w = m[0].rstrip(".")
        start = not re.search(r"[\w,;:)%&/–—-]\s*[\"'(]*$", text[:m.start()])
        if w == "I" or w.isdigit() or not re.search(r"[A-Za-z]", w):
            continue
        if re.search(r"[A-Z+#]", w[1:]) or (w[0].isupper() and not start):
            out.append(w)
    return out


def _problem(text: str, src: _Source, whole: _Source, gaps: list[str], overlap: bool = True,
             names: _Source | None = None) -> str | None:
    """Why `text` is not supported by `src`, or None. Tool names may come from anywhere in the profile."""
    text = text.replace("**", "")
    bad = _nums(text) - src.nums
    if bad:
        return f"unsupported numbers {sorted(bad)}"
    for g in gaps:
        if _phrase(g) in _phrase(text):
            return f"skill not in profile: {g}"
    unknown = [t for t in _named_terms(text) if not whole.knows(t) and not (names and names.knows(t))]
    if unknown:
        return f"names not in profile: {', '.join(dict.fromkeys(unknown))}"
    for kind, rx in CLAIM_KINDS.items():
        m = rx.search(text)
        if m and not rx.search(src.text):
            return f"unsupported {kind} claim: {m[0]}"
    if overlap:
        content = {w[:5] for w in _words(text) if w not in STOP}
        if content and len(content & src.stems) / len(content) < MIN_OVERLAP:
            return "too little in common with the profile"
    return None


def _source_text(item: dict) -> str:
    return " . ".join([item.get("name", ""), item.get("company", ""), item.get("title", ""),
                       item.get("tech", ""), *item.get("bullets", [])])


def _orig_bullets(item):
    out = []
    for b in item.get("bullets", []):
        verb, _, rest = b.partition(" ")
        out.append({"verb": verb.strip("*"), "text": rest})
    return out


def _bullet_text(b: dict) -> str:
    return f"{b.get('verb', '')} {b.get('text', '')}".strip()


def _sentences(p: str) -> list[str]:
    out: list[str] = []
    for s in re.split(r"(?<=[.!?])\s+", p.strip()):
        if out and ABBREV.search(out[-1]):
            out[-1] += " " + s
        else:
            out.append(s)
    return [s for s in out if s]


def _check_cover(cl: dict, whole: _Source, jd: str, company: str, role: str, gaps: list[str],
                 warn: list[str]) -> dict:
    posting = _Source(jd, company, role)
    either = _Source(whole.text, posting.text)
    # The company and job title are given by the user, so they are never a claim ("Senior ...", "Studio 54").
    given = [re.compile(rf"(?<!\w){re.escape(x)}(?!\w)", re.I) for x in (company, role) if x]

    def problem(s: str) -> str | None:
        for rx in given:
            s = rx.sub("it", s)
        if PAST_CLAIM.search(s):
            return _problem(s, whole, whole, gaps)
        if FIRST_PERSON.search(s):
            return _problem(s, whole, whole, gaps, overlap=False, names=posting)
        # About the employer: the posting is a valid source too.
        bad = _nums(s) - either.nums
        if bad:
            return f"unsupported numbers {sorted(bad)}"
        unknown = [t for t in _named_terms(s) if not either.knows(t)]
        return f"names not in profile or job description: {', '.join(unknown)}" if unknown else None

    paragraphs = []
    for p in cl.get("paragraphs") or []:
        keep = []
        for s in _sentences(p):
            why = problem(s)
            if why:
                warn.append(f"Cover letter: removed sentence ({why}): {s[:80]}")
            else:
                keep.append(s)
        if keep:
            paragraphs.append(" ".join(keep))
    if cl.get("paragraphs") and not paragraphs:
        warn.append("Cover letter: nothing left after checks, so none was created")

    greeting, closing = cl.get("greeting") or "", cl.get("closing") or ""
    if len(greeting) > 80 or not greeting or any(
            w not in GREETING_WORDS and w not in posting.words for w in _words(greeting)):
        greeting = "Dear Hiring Team,"
    if len(closing) > 40 or not closing or _nums(closing):
        closing = "Sincerely,"
    return {**cl, "greeting": greeting, "paragraphs": paragraphs, "closing": closing}


def validate(content: dict, profile: dict, jd: str = "", company: str = "", role: str = "") -> tuple[dict, list[str]]:
    warn: list[str] = []
    allowed = {i.lower(): i for s in profile["skills"] for i in s["items"]}
    cats = {s["category"] for s in profile["skills"]}

    skills = []
    for s in content.get("skills", []):
        items = []
        for i in s.get("items", []):
            if i.lower() in allowed:
                items.append(allowed[i.lower()])
            else:
                warn.append(f"Removed skill not in profile: {i}")
        if items:
            skills.append({"category": s["category"] if s["category"] in cats else "Other", "items": items})
    content["skills"] = skills or profile["skills"]
    content.setdefault("jd_keywords", {"hard": [], "soft": []})

    header = profile.get("header", {})
    whole = _Source(
        header.get("name", ""), header.get("location", ""), profile.get("summary", ""),
        *[f"{s['category']} . {' . '.join(s['items'])}" for s in profile["skills"]],
        *[_source_text(x) + " . " + x.get("dates", "") for x in profile["experience"] + profile["projects"]],
        *[" . ".join(str(v) for v in e.values()) for e in profile.get("education", [])],
        *profile.get("achievements", []))
    gaps = [k for k in content["jd_keywords"].get("hard", []) if _words(k) and not whole.knows(k)]

    def fix(section, key):
        src = {x["id"]: x for x in profile[key]}
        out = []
        for e in content.get(section, []):
            item = src.get(e.get("id"))
            if not item:
                warn.append(f"Dropped unknown {section} id {e.get('id')}")
                continue
            source = _Source(_source_text(item))
            label = item.get("company") or item.get("name")
            good = []
            for b in e.get("bullets", []):
                text = _bullet_text(b)
                why = _problem(text, source, whole, gaps)
                if why:
                    warn.append(f"Dropped bullet ({why}): {text[:80]}")
                    continue
                good.append(b)
                moved = [i for i in allowed.values() if _phrase(i) in _phrase(text) and not source.knows(i)]
                if moved:
                    warn.append(f"Check: {', '.join(moved)} is in your skills but not in your {label} entry: {text[:60]}")
            out.append({**item, "bullets": good or _orig_bullets(item)[:2]})
        return out

    exp = fix("experience", "experience")
    seen = {e["id"] for e in exp}
    exp += [{**x, "bullets": _orig_bullets(x)[:1]} for x in profile["experience"] if x["id"] not in seen]
    order = [x["id"] for x in profile["experience"]]
    content["experience_full"] = sorted(exp, key=lambda e: order.index(e["id"]))
    content["projects_full"] = fix("projects", "projects")[:4] or [
        {**p, "bullets": _orig_bullets(p)[:1]} for p in profile["projects"][:3]]

    why = _problem(content.get("summary", ""), whole, whole, gaps)
    if why:
        warn.append(f"Summary replaced with your profile summary ({why})")
        content["summary"] = profile.get("summary", "")

    source = _Source(*profile.get("achievements", []))
    ach = []
    for a in content.get("achievements", [])[:2]:
        why = _problem(_bullet_text(a), source, whole, gaps)
        if why:
            warn.append(f"Dropped achievement ({why}): {_bullet_text(a)[:80]}")
        else:
            ach.append(a)
    content["achievements"] = ach

    if content.get("cover_letter"):
        content["cover_letter"] = _check_cover(content["cover_letter"], whole, jd, company, role, gaps, warn)
    return content, warn
