"""Cross-platform headless browser A4 PDF exporter (zero hardcoded OS paths)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Optional


def find_browser_binary() -> Optional[str]:
    """Locate Chrome, Chromium, or Edge on macOS, Linux, or Windows."""
    candidates = [
        "google-chrome",
        "chromium",
        "chromium-browser",
        "msedge",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for cand in candidates:
        if Path(cand).exists():
            return cand
        found = shutil.which(cand)
        if found:
            return found
    return None


def export_html_to_pdf(html_path: Path, pdf_path: Path, timeout_sec: int = 120) -> Path:
    """Render an HTML ballot or transcript to A4 PDF via headless Chrome/Chromium/Edge."""
    browser = find_browser_binary()
    if not browser:
        raise RuntimeError(
            "No headless Chrome/Chromium/Edge binary found on PATH. "
            "Open the HTML file directly in any browser and press Print -> Save as PDF."
        )
    src = Path(html_path).resolve()
    dst = Path(pdf_path).expanduser().resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={dst}",
            src.as_uri(),
        ],
        check=True,
        capture_output=True,
        timeout=timeout_sec,
    )
    return dst
