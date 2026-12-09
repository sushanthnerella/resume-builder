"""LaTeX escaping and small text helpers."""
import re

_ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
_RE = re.compile("|".join(re.escape(k) for k in _ESCAPES))


def escape(text: str) -> str:
    """Escape LaTeX special characters in plain text."""
    if text is None:
        return ""
    return _RE.sub(lambda m: _ESCAPES[m.group(0)], str(text))


def bold_first_word(text: str) -> str:
    """Escape a bullet and wrap its leading action verb in \\textbf{}."""
    text = text.strip()
    if not text:
        return ""
    head, _, rest = text.partition(" ")
    return rf"\textbf{{{escape(head)}}}" + (f" {escape(rest)}" if rest else "")
