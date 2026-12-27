from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .repair import Report, UngarbleError, check, fix


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ungarble", description="Fix PDFs whose text copies, searches or extracts as garbage.")
    p.add_argument("pdf", type=Path, help="the PDF to repair")
    p.add_argument("output", type=Path, nargs="?", help="where to save the result (default: NAME.fixed.pdf)")
    p.add_argument("-l", "--lang", default="eng", help="Tesseract language of the text, like eng, deu or eng+rus (default: eng)")
    p.add_argument("--check", action="store_true", help="only report, write nothing")
    p.add_argument("--max-pages", type=int, metavar="N", help="read at most N pages (default: as many as needed)")
    p.add_argument("--jobs", type=int, metavar="N", help="pages to read at the same time")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    p.add_argument("--version", action="version", version=__version__)
    return p


def _print(report: Report) -> None:
    print(f"Read {report.pages_read} of {report.pages} pages\n")
    label = {"ok": "OK         ", "broken": "BROKEN     ", "unclear": "UNCLEAR    ", "symbols": "SYMBOLS    ", "unsupported": "UNSUPPORTED"}
    for font in sorted(report.fonts, key=lambda f: -f.letters):
        if font.problem == "no map":
            right = ", no character map"
        elif font.agreement is None or font.status in ("symbols", "unsupported"):
            right = ""
        else:
            right = f", {font.agreement:.0%} of them correct"
        print(f"  {label[font.status]}  {font.name}: {font.letters} letters{right}")
    print()
    if report.output:
        print(f"Fixed. Saved as {report.output}")
        if report.unread_letters:
            print(f"{report.unread_letters} letters could not be read. They now copy as \ufffd instead of a wrong letter.")
    elif report.broken:
        print("Some text is garbled. Run without --check to repair it.")
    elif report.unclear:
        print("Some text could not be checked. Is --lang right? Formulas and symbols can't be repaired.")
    else:
        print("Nothing to fix.")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    try:
        options = {"max_pages": args.max_pages, "jobs": args.jobs}
        if args.check:
            report = check(args.pdf, args.lang, **options)
        else:
            report = fix(args.pdf, args.output or args.pdf.with_suffix(".fixed.pdf"), args.lang, **options)
    except UngarbleError as error:
        print(f"ungarble: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report.as_dict(), indent=2, ensure_ascii=False))
    else:
        _print(report)
    if report.output:
        return 0
    return 1 if report.broken else 2 if report.unclear else 0


if __name__ == "__main__":
    sys.exit(main())
