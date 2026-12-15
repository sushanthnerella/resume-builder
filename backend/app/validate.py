"""No-fabrication checks: LLM output is filtered against the profile."""
import re

NUM = re.compile(r"\d[\d,.]*")


def _nums(s: str) -> set[str]:
    return {n.rstrip(".,").replace(",", "") for n in NUM.findall(s or "")}


def _source_text(item: dict) -> str:
    return " ".join([item.get("name", ""), item.get("tech", ""), *item.get("bullets", [])])


def _orig_bullets(item):
    out = []
    for b in item.get("bullets", []):
        verb, _, rest = b.partition(" ")
        out.append({"verb": verb.strip("*"), "text": rest})
    return out


def validate(content: dict, profile: dict) -> tuple[dict, list[str]]:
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

    all_profile_nums = _nums(" ".join(_source_text(x) for x in profile["experience"] + profile["projects"])
                             + " " + " ".join(profile.get("achievements", [])) + " " + profile.get("summary", ""))

    def fix(section, key):
        src = {x["id"]: x for x in profile[key]}
        out = []
        for e in content.get(section, []):
            item = src.get(e.get("id"))
            if not item:
                warn.append(f"Dropped unknown {section} id {e.get('id')}")
                continue
            ok_nums = _nums(_source_text(item))
            good = []
            for b in e.get("bullets", []):
                bad = _nums(b.get("verb", "") + " " + b.get("text", "")) - ok_nums
                if bad:
                    warn.append(f"Dropped bullet with unsupported numbers {sorted(bad)}: {b.get('text','')[:60]}")
                else:
                    good.append(b)
            out.append({**item, "bullets": good or _orig_bullets(item)[:2]})
        return out

    exp = fix("experience", "experience")
    seen = {e["id"] for e in exp}
    exp += [{**x, "bullets": _orig_bullets(x)[:1]} for x in profile["experience"] if x["id"] not in seen]
    order = [x["id"] for x in profile["experience"]]
    content["experience_full"] = sorted(exp, key=lambda e: order.index(e["id"]))
    content["projects_full"] = fix("projects", "projects")[:4] or [
        {**p, "bullets": _orig_bullets(p)[:1]} for p in profile["projects"][:3]]

    bad = _nums(content.get("summary", "")) - all_profile_nums
    if bad:
        warn.append(f"Summary had unsupported numbers {sorted(bad)}; using profile summary")
        content["summary"] = profile.get("summary", "")
    ach = []
    for a in content.get("achievements", [])[:2]:
        if _nums(a.get("verb", "") + " " + a.get("text", "")) - all_profile_nums:
            warn.append("Dropped achievement with unsupported numbers")
        else:
            ach.append(a)
    content["achievements"] = ach
    content.setdefault("jd_keywords", {"hard": [], "soft": []})
    return content, warn
