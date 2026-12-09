"""Compile .tex → PDF with tectonic or pdflatex, and report page count."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


class CompileError(RuntimeError):
    pass


@dataclass
class CompileResult:
    pdf: bytes
    pages: int
    log: str


def _engine() -> list[str]:
    if shutil.which("tectonic"):
        return ["tectonic", "--keep-logs", "resume.tex"]
    if shutil.which("pdflatex"):
        return ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "resume.tex"]
    raise CompileError("No LaTeX engine found (install tectonic or pdflatex).")


def compile_tex(tex: str, timeout: int = 90) -> CompileResult:
    cmd = _engine()
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        (wd / "resume.tex").write_text(tex, encoding="utf-8")
        proc = subprocess.run(cmd, cwd=wd, capture_output=True, text=True, timeout=timeout)
        log = proc.stdout + proc.stderr
        pdf_path = wd / "resume.pdf"
        if proc.returncode != 0 or not pdf_path.exists():
            raise CompileError(log[-4000:])
        pdf = pdf_path.read_bytes()
        pages = len(PdfReader(pdf_path).pages)
    return CompileResult(pdf=pdf, pages=pages, log=log)


def pdf_text(pdf: bytes) -> str:
    import io

    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf)).pages)
