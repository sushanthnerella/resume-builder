"""LaTeX escaping, Jinja2 rendering and pdflatex compilation."""
import os
import re
import subprocess
import tempfile
from pathlib import Path

import jinja2
from pypdf import PdfReader

_MAP = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"$\sim$", "^": r"\textasciicircum{}",
}


def esc(text) -> str:
    """Escape LaTeX specials, then turn **bold** into \\textbf{bold}."""
    s = "".join(_MAP.get(c, c) for c in str(text or ""))
    return re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", s)


_env = jinja2.Environment(
    loader=jinja2.FileSystemLoader(Path(__file__).parent / "templates"),
    block_start_string="((*", block_end_string="*))",
    variable_start_string="(((", variable_end_string=")))",
    comment_start_string="((=", comment_end_string="=))",
    trim_blocks=True, lstrip_blocks=True, autoescape=False, undefined=jinja2.StrictUndefined,
)
_env.filters["e"] = esc


def render(template: str, **ctx) -> str:
    return _env.get_template(template).render(**ctx)


class CompileError(RuntimeError):
    pass


def compile_pdf(tex: str) -> tuple[bytes, int]:
    """Compile with pdflatex; return (pdf bytes, page count)."""
    with tempfile.TemporaryDirectory() as d:
        Path(d, "doc.tex").write_text(tex, encoding="utf-8")
        env = {**os.environ, "HOME": d, "TEXMFVAR": d, "TEXMFCONFIG": d}
        p = subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
            cwd=d, capture_output=True, text=True, timeout=60, env=env,
        )
        pdf = Path(d, "doc.pdf")
        if p.returncode != 0 or not pdf.exists():
            raise CompileError(p.stdout[-2000:])
        data = pdf.read_bytes()
    return data, len(PdfReader(__import__("io").BytesIO(data)).pages)


def pdf_text(data: bytes) -> str:
    import io
    return "\n".join(pg.extract_text() or "" for pg in PdfReader(io.BytesIO(data)).pages)
