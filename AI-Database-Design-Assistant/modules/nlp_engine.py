"""Entity / attribute / relationship extraction. Uses spaCy (if installed with
en_core_web_sm) to confirm nouns; otherwise falls back to rule-based parsing."""
import re
try:
    import spacy
    _nlp = spacy.load("en_core_web_sm")
except Exception:
    _nlp = None

IRREG = {"people": "person", "children": "child", "men": "man", "women": "woman"}
STOP = {"database", "system", "application", "data", "information", "detail", "table", "record",
        "requirement", "multiple", "many", "each", "management", "project", "app", "one", "name",
        "email", "phone", "code", "date"}
HIER = {"has", "have", "contains", "contain", "offers", "offer", "owns", "manages", "employs",
        "includes", "include", "hosts", "provides"}
JUNCTION = {"enroll": "enrollment", "teach": "teaching", "borrow": "borrowing", "order": "order_item"}
ATTR_MAP = {"phone_number": "phone", "telephone": "phone", "mail": "email", "e_mail": "email"}


def singular(w):
    w = w.lower().strip()
    if w in IRREG: return IRREG[w]
    if w.endswith("ies") and len(w) > 4: return w[:-3] + "y"
    if re.search(r"(sses|xes|ches|shes|zes)$", w): return w[:-2]
    if w.endswith(("ss", "us", "is")) or not w.endswith("s"): return w
    return w[:-1]


def sentences(text): return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
def split_list(s): return [x.strip(" .") for x in re.split(r",|\band\b|&", s) if x.strip(" .")]
def is_attr_sentence(s): return bool(re.match(r"(?i)(store|record|keep|track|save|capture)\b", s))


def extract_entities(text):
    nouns = {t.lemma_.lower() for t in _nlp(text) if t.pos_ in ("NOUN", "PROPN")} if _nlp else None
    found = []
    def add(w):
        w = singular(re.sub(r"[^a-z_ ]", "", w.lower()).strip().split(" ")[-1] if w.strip() else "")
        if len(w) > 2 and w not in STOP and w not in found and (nouns is None or w in nouns or w + "s" in nouns):
            found.append(w)
    for s in sentences(text):
        if is_attr_sentence(s): continue
        low = s.lower()
        m = re.search(r"\b(?:with|including|includes|containing|contains)\s+(.+?)(?:\s+(?:where|that|which|so)\b|[.!?]?$)", low)
        if m:
            for it in split_list(m.group(1)):
                if len(it.split()) <= 2: add(it)
        for m in re.finditer(r"\beach\s+(\w+)", low): add(m.group(1))
        for m in re.finditer(r"\b(?:many|multiple|several|more than one)\s+(\w+)", low): add(m.group(1))
        for m in re.finditer(r"\bbelongs to (?:a |an |one )?(\w+)", low): add(m.group(1))
    return found


def attr_name(ent, a):
    parts = [singular(p) if i == len(a.split()) - 1 else p for i, p in enumerate(a.lower().split())]
    a = "_".join(parts)
    a = ATTR_MAP.get(a, a)
    return f"{ent}_{a}" if a in ("name", "code", "title") else a


def extract_attributes(text, ents):
    attrs = {e: [] for e in ents}
    for s in sentences(text):
        if not is_attr_sentence(s): continue
        rest = re.sub(r"(?i)^\w+\s+(?:the\s+)?", "", s)
        last = ents[0]
        for it in split_list(rest):
            w = it.lower().split()
            if len(w) >= 2 and singular(w[0]) in ents:
                last, a = singular(w[0]), " ".join(w[1:])
            else:
                a = it
            n = attr_name(last, a)
            if n not in attrs[last]: attrs[last].append(n)
    return attrs


def extract_relations(text, ents):
    rels = []
    def add(a, b, t, verb=""):
        if a == b or any({r["a"], r["b"]} == {a, b} for r in rels): return
        r = dict(a=a, b=b, type=t)
        if t == "M:N": r["junction"] = JUNCTION.get(verb, f"{a}_{b}")
        rels.append(r)
    clauses = [c for s in sentences(text) for c in re.split(r",?\s+and\s+(?=each\b)", s)]
    for s in clauses:
        if is_attr_sentence(s): continue
        low = s.lower()
        words = re.findall(r"[a-z_]+", low)
        mentioned = [singular(w) for w in words if singular(w) in ents]
        m = re.search(r"\beach\s+(\w+)", low)
        subj = singular(m.group(1)) if m else (mentioned[0] if mentioned else None)
        if subj not in ents: continue
        for m in re.finditer(r"(\w+)\s+(?:in\s+|to\s+|for\s+)?(?:many|multiple|several|more than one)\s+(\w+)", low):
            verb, obj = m.group(1), singular(m.group(2))
            if obj not in ents: continue
            if verb in HIER: add(subj, obj, "1:N")
            else: add(subj, obj, "M:N", verb)
        for m in re.finditer(r"(?:belongs to|works in|works for|is part of|is in)\s+(?:a |an |one |exactly one )?(\w+)", low):
            if singular(m.group(1)) in ents: add(singular(m.group(1)), subj, "1:N")
        for m in re.finditer(r"\bhas\s+(?:exactly one|only one|a single|one)\s+(\w+)", low):
            if singular(m.group(1)) in ents: add(subj, singular(m.group(1)), "1:1")
    return rels


def analyze(text):
    ents = extract_entities(text)
    if not ents: raise ValueError("No entities found. Try listing them, e.g. 'with students, courses and teachers'.")
    return dict(entities=ents, attributes=extract_attributes(text, ents), relations=extract_relations(text, ents))
