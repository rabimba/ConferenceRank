"""Shared venue resolver: match upstream CFP/stats sources to CORE venues.

Tier 1: DBLP venue slug (dblp.org/db/conf/{slug}) exact match.
Tier 2: explicit OVERRIDES (source name -> CORE id), then ALIASES-normalized
        unique acronym match across core + extra venues.
Tier 3: fuzzy normalized-title match (ratio >= 0.8), rank-aware tie-break.
"""

import re
from difflib import SequenceMatcher

# community acronym -> CORE acronym (normalized); ported from merge.py
ALIASES: dict[str, str] = {
    "oakland": "sp",
    "ieeep": "sp",
    "www": "thewebconf",
    "naacl": "naaclhlt",
    "siggrapha": "siggraphasia",
    "acmsiggraphasia": "siggrapha",
    "acmsiggraph": "siggraph",
    "sigkdd": "kdd",
    "wisec": "acmwisec",
    "usenixatc": "usenix",
    "sigopsatc": "usenix",
    "esecfse": "fse",
}

# upstream source name (normalized) -> CORE numeric id, for names acronyms alone cannot disambiguate
OVERRIDES: dict[str, str] = {
    "sigkdd": "26",
    "acmsiggraph": "38",
    "ieeevr": "758",
    "siggraphasia": "957",
    "acmsiggraphasia": "957",
    "sigopsatc": "1838",
    "usenixatc": "1838",
    "ec": "14",
    "hri": "2310",
    "esecfse": "52",
}

# Context-sensitive overrides: (norm_acr, substring_in_norm_src_title) -> CORE id.
CONTEXT_OVERRIDES: list[tuple[str, str, str]] = [
    ("atc", "annualtechnical", "1838"),
]

# Known upstream collisions where a feed entry's acronym/DBLP slug collides with
# an unrelated CORE venue: (norm_acr, substring_in_norm_src_title) -> rejected CORE id.
REJECT_MATCHES: list[tuple[str, str, str]] = [
    ("wisa", "webinformation", "1494"),
    ("chase", "connectedhealth", "2348"),
    ("atc", "annualtechnical", "921"),
    ("cicai", "caai", "909"),
]

_INVALID_DBLP_SLUGS = {"n", "na", "none", "null", "tbd", "tba", "nodblp", "no dblp"}

_BOILERPLATE_TOKENS = {
    "the", "and", "of", "on", "in", "for", "to", "at", "by", "an", "a", "with",
    "from", "its", "international", "conference", "symposium", "workshop",
    "annual", "joint", "proceedings", "advances", "acm", "ieee", "usenix",
    "ifip", "eai", "sig", "sigops", "sigsoft", "sigplan", "sigcomm", "sigmod",
    "sigir", "sigchi", "siggraph", "sigkdd", "sigspatial", "caai", "sgai", "ima",
    "1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th",
    "was", "previously",
}

AREA_TO_CATEGORY = {
    "AI": "Artificial Intelligence",
    "CG": "Computer Vision & Multimedia",
    "CT": "Theory of Computation",
    "DB": "Data Management & Mining",
    "DS": "Distributed Systems & Networks",
    "HI": "Human-Computer Interaction",
    "MX": "General & Interdisciplinary CS",
    "NW": "Distributed Systems & Networks",
    "SC": "Cybersecurity & Privacy",
    "SE": "Software Engineering & PL",
}

DEFAULT_CATEGORY = "General & Interdisciplinary CS"

_RANK_ORDER = {"A*": 0, "A": 1, "B": 2, "C": 3}


def norm_acr(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def area_to_categories(areas: list[str]) -> list[str]:
    if not areas:
        return [DEFAULT_CATEGORY]
    return sorted({AREA_TO_CATEGORY.get(a, DEFAULT_CATEGORY) for a in areas})


def _dblp_slug(url: str) -> str:
    if not url:
        return ""
    raw = url.strip()
    if raw.lower() in _INVALID_DBLP_SLUGS:
        return ""
    m = re.search(r"dblp\.(?:org|uni-trier\.de|dagstuhl\.de)/(?:db/)?conf/([^/?#]+?)(?:/index\.html)?/?$",
                  raw)
    if m:
        slug = m.group(1).lower()
        return "" if slug in _INVALID_DBLP_SLUGS else slug
    # ccfddl sometimes stores the bare DBLP slug ("dblp: mlsys")
    s = raw.rstrip("/").lower()
    if s in _INVALID_DBLP_SLUGS:
        return ""
    return s if re.fullmatch(r"[a-z0-9][a-z0-9\-.]*", s) else ""


def _content_tokens(title: str) -> set[str]:
    cleaned = re.sub(r"\([^)]*\)", " ", title or "")
    words = re.findall(r"[a-z0-9]{2,}", cleaned.lower())
    return {w for w in words if w not in _BOILERPLATE_TOKENS and not w.isdigit()}


def _content_str(title: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", " ", title or "")
    words = re.findall(r"[a-z0-9]{2,}", cleaned.lower())
    kept = [w for w in words if w not in _BOILERPLATE_TOKENS and not w.isdigit()]
    return " ".join(kept)


def _title_scores(src_title: str, cand_title: str) -> tuple[float, float, float]:
    """Return (jaccard, overlap_min, seq_ratio) on boilerplate-stripped content."""
    a, b = _content_tokens(src_title), _content_tokens(cand_title)
    if not a or not b:
        return 0.0, 0.0, 0.0
    inter = len(a & b)
    jacc = inter / len(a | b)
    ovlp = inter / min(len(a), len(b))
    ratio = SequenceMatcher(None, _content_str(src_title), _content_str(cand_title)).ratio()
    return jacc, ovlp, ratio


def titles_compatible(src_title: str, cand_title: str, strict: bool = False) -> bool:
    """True when two multi-word titles plausibly refer to the same conference.

    If either title is empty or a bare acronym (<2 content tokens), returns True
    so acronym-only callers (e.g., OpenReview pre-lookup) are not blocked.
    """
    a, b = _content_tokens(src_title), _content_tokens(cand_title)
    if len(a) < 2 or len(b) < 2:
        return True
    jacc, ovlp, ratio = _title_scores(src_title, cand_title)
    if strict:
        return (jacc >= 0.45) or (ovlp >= 0.65 and ratio >= 0.6)
    return (jacc >= 0.3) or (ovlp >= 0.5) or (ratio >= 0.55)


def _acronyms_related(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    if ALIASES.get(a) == b or ALIASES.get(b) == a:
        return True
    return (len(a) >= 5 and a in b) or (len(b) >= 5 and b in a)


def _edition_key(v: dict) -> int:
    ed = (v.get("source_edition") or "").upper()
    if ed.startswith("ICORE"):
        return 0
    if ed.startswith("CORE"):
        return 1
    if ed.startswith("ERA"):
        return 2
    return 3


def _venue_slug(v: dict) -> str:
    url = v.get("dblp_url") or ""
    return _dblp_slug(url) if url else ""


def _rank_key(v: dict) -> int:
    return _RANK_ORDER.get(v.get("rank", ""), 9)


def _acr_key(v: dict) -> str:
    return norm_acr(v.get("acronym", ""))


def acr_from_group_id(gid: str) -> str | None:
    """OpenReview venue group id -> acronym: the path segment before the year.
    'AAAI.org/2027/Conference' -> 'AAAI'; 'ACM.org/TheWebConf/2027/Conference' -> 'TheWebConf'."""
    if not re.match(r"^.+/20(?:2[5-9])/Conference$", gid):
        return None
    parts = gid.split("/")
    if len(parts) < 3:
        return None
    acr = re.sub(r"\.(org|cc|net|io|ai)$", "", parts[-3].strip(), flags=re.IGNORECASE)
    return acr or None


def _is_rejected(acr: str, title: str, venue: dict) -> bool:
    nt = norm_acr(title)
    vid = venue.get("id")
    for r_acr, r_sub, r_vid in REJECT_MATCHES:
        if acr == r_acr and r_sub in nt and vid == r_vid:
            return True
    return False


def resolve_venue(
    title: str,
    acronym: str,
    dblp_url: str | None,
    core: list[dict],
    extra_venues: list[dict] | None = None,
) -> dict | None:
    universe = list(core) + (extra_venues or [])
    acr = norm_acr(acronym)
    src_slug = _dblp_slug(dblp_url or "")

    # Tier 1: DBLP slug (authoritative except known upstream bad-slug collisions).
    if src_slug:
        hits = [
            v for v in universe
            if _venue_slug(v) == src_slug and not _is_rejected(acr, title, v)
        ]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            hits.sort(key=lambda v: (
                -_title_scores(title, v.get("title", ""))[0],
                _edition_key(v),
                _rank_key(v),
            ))
            return hits[0]

    # Tier 2a: explicit overrides (highest priority for known collisions)
    by_id = {v["id"]: v for v in universe}
    if acr:
        nt = norm_acr(title)
        for c_acr, c_sub, c_vid in CONTEXT_OVERRIDES:
            if acr == c_acr and c_sub in nt and c_vid in by_id:
                return by_id[c_vid]
        if acr in OVERRIDES and OVERRIDES[acr] in by_id:
            return by_id[OVERRIDES[acr]]

    # Tier 2b: alias-normalized acronym.
    # Guard against two unrelated venues sharing an acronym when DBLP slugs conflict
    # and titles have near-zero overlap (e.g. Connected Health CHASE vs ICSE CHASE).
    lookups = [acr]
    if acr:
        if acr in ALIASES:
            lookups.append(ALIASES[acr])
        lookups += [src for src, dst in ALIASES.items() if dst == acr]

    has_full_title = len(_content_tokens(title)) >= 2
    for lookup in lookups:
        if not lookup:
            continue
        hits = [
            v for v in universe
            if _acr_key(v) == lookup and not _is_rejected(acr, title, v)
        ]
        if len(hits) == 1:
            cand = hits[0]
            cand_slug = _venue_slug(cand)
            if src_slug and cand_slug and src_slug != cand_slug and has_full_title:
                jacc, ovlp, ratio = _title_scores(title, cand.get("title", ""))
                if jacc < 0.25 and ovlp < 0.4 and ratio < 0.5:
                    continue
            return cand
        if len(hits) > 1 and has_full_title:
            compat = [h for h in hits if titles_compatible(title, h.get("title", ""), strict=True)]
            if compat:
                compat.sort(key=lambda v: (
                    -_title_scores(title, v.get("title", ""))[0],
                    _edition_key(v),
                    _rank_key(v),
                ))
                return compat[0]

    # Tier 3: boilerplate-stripped fuzzy title match.
    # Prevents false merges driven by shared prefixes ("ACM International Conference on...").
    src_tokens = _content_tokens(title)
    if len(src_tokens) >= 2:
        scored = []
        norm_full_src = norm_acr(title)
        for v in universe:
            if _is_rejected(acr, title, v):
                continue
            cand_slug = _venue_slug(v)
            if src_slug and cand_slug and src_slug != cand_slug:
                continue
            cand_title = v.get("title", "")
            cand_tokens = _content_tokens(cand_title)
            if len(cand_tokens) < 2:
                continue
            jacc, ovlp, ratio = _title_scores(title, cand_title)
            cand_acr = _acr_key(v)
            if acr and cand_acr and not _acronyms_related(acr, cand_acr):
                # Different acronyms: demand >=3 content tokens and near-identical full title
                # (including sponsor like ACM vs IEEE vs CAAI) to block SoCC->CLOUD, CICAI->IJCAI.
                full_ratio = SequenceMatcher(None, norm_full_src, norm_acr(cand_title)).ratio()
                if len(src_tokens) >= 3 and jacc >= 0.85 and ratio >= 0.92 and full_ratio >= 0.90:
                    scored.append((jacc, ratio, -_edition_key(v), -_rank_key(v), v))
            else:
                if jacc >= 0.70 and ratio >= 0.82:
                    scored.append((jacc, ratio, -_edition_key(v), -_rank_key(v), v))
        if scored:
            scored.sort(key=lambda t: (t[0], t[1], t[2], t[3]), reverse=True)
            return scored[0][4]

    return None
