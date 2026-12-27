<p align="center"><img src="assets/logo.svg" alt="ungarble logo" width="88"></p>
<h1 align="center">ungarble</h1>
<p align="center">
  <a href="#quick-start"><img src="https://img.shields.io/badge/Quick_start-1a1a1a?style=for-the-badge" alt="Quick start"></a>
  <a href="#benchmark"><img src="https://img.shields.io/badge/Benchmark-1a1a1a?style=for-the-badge" alt="Benchmark"></a>
  <a href="#how-it-works"><img src="https://img.shields.io/badge/How_it_works-1a1a1a?style=for-the-badge" alt="How it works"></a>
  <a href="#limits"><img src="https://img.shields.io/badge/Limits-1a1a1a?style=for-the-badge" alt="Limits"></a>
</p>
<p align="center">
  <strong>Fix PDFs whose text copies, searches or extracts as garbage.</strong><br>
  Repairs the font instead of turning your pages into pictures.
</p>
<p align="center">
  <a href="https://github.com/naimatullah32/ungarble/actions/workflows/test.yml"><img src="https://github.com/naimatullah32/ungarble/actions/workflows/test.yml/badge.svg" alt="test status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-%3E%3D3.10-3776AB.svg?logo=python&logoColor=white" alt="Python 3.10 or newer">
</p>

---

The PDF looks fine. You copy a sentence, and you get `7KHTXLFNEURZQ`. Search finds nothing, screen readers read nonsense, and your AI pipeline indexes garbage.

<p align="center"><img src="assets/demo.svg" width="680" alt="The same line copied before and after ungarble"></p>

The usual answer is to run OCR over the whole file with OCRmyPDF's `--force-ocr`. That turns every page into a picture: files grow, and sharp text becomes pixels. ungarble rebuilds only the missing piece, the font's character map. The page is not redrawn.

## Quick start

You need [Python](https://www.python.org/downloads/) 3.10 or newer, [Git](https://git-scm.com/downloads) and Tesseract.

**1. Install Tesseract**

| System | Command |
| --- | --- |
| Windows | `winget install UB-Mannheim.TesseractOCR` |
| macOS | `brew install tesseract` |
| Ubuntu, Debian | `sudo apt install tesseract-ocr` |

**2. Install ungarble**

```bash
pip install git+https://github.com/naimatullah32/ungarble
```

**3. Repair a PDF.** Open a terminal in the folder with your PDF:

```bash
ungarble broken.pdf
```

The result is saved next to it as `broken.fixed.pdf`. Open it, copy a sentence and paste it somewhere to check.

To look without writing anything, use `ungarble broken.pdf --check`.

### Try it on a real file

No broken PDF at hand? Download [tracemonkey.pdf](https://github.com/mozilla/pdf.js/blob/master/test/pdfs/tracemonkey.pdf), and copy the labels of the bar chart on page 12. You get `!"#$!"#%`. Run `ungarble tracemonkey.pdf`, and copy the same labels from `tracemonkey.fixed.pdf`: `0% 10% 20%`.

### What the result means

| Word | Meaning |
| --- | --- |
| `OK` | This font copies correctly. It is left alone |
| `BROKEN` | This font copies as garbage. It is repaired, unless you use `--check` |
| `UNCLEAR` | Too little text, or OCR could not read it well. It is left alone |
| `SYMBOLS` | Formulas or icons. They are left alone |
| `UNSUPPORTED` | A kind of font ungarble can't repair yet |

### Other languages

Name the language of the text, or the repair is refused or wrong: `ungarble vertrag.pdf --lang deu`. For two languages, use `--lang eng+deu`. Each language needs its Tesseract data, for example `sudo apt install tesseract-ocr-deu`. The Windows installer lets you choose languages.

### Something went wrong?

| Message | What to do |
| --- | --- |
| `ungarble` is not recognized, or command not found | Run `python -m ungarble.cli broken.pdf` instead |
| Tesseract is not installed | Install it, then open a new terminal. If it is still not found, set `TESSERACT` to the full path of the program |
| Tesseract has no language data | Install the data for that language, or correct `--lang` |
| This PDF has no text, only pictures | It is a scan. Use [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF) |
| This PDF is protected, or needs a password | Save an unprotected copy first, if you are allowed to |

## Use it from Python

For example before you index documents:

```python
import ungarble

report = ungarble.fix("broken.pdf", "fixed.pdf", lang="eng")
if report.output:
    print("repaired", [f.name for f in report.fonts if f.status == "broken"])
```

Nothing is uploaded. Everything runs on your computer, and your original file is never changed.

## Benchmark

We took six English PDFs that copy correctly, scrambled their character maps, and repaired them with both tools. The table shows how many of the original words can be extracted.

| File | Pages | Broken | ungarble | OCRmyPDF | Original | ungarble | OCRmyPDF |
| --- | --- | --- | --- | --- | --- | --- | --- |
| issue1350.pdf | 3 | 0.5% | 99.8% | 99.1% | 116 KB | 92 KB, 2 s | 877 KB, 4 s |
| issue11913.pdf | 1 | 0.0% | 100.0% | 99.9% | 33 KB | 33 KB, 4 s | 1600 KB, 6 s |
| issue14438.pdf | 1 | 0.3% | 99.7% | 98.4% | 128 KB | 132 KB, 4 s | 193 KB, 5 s |
| perf_structure_annotations.pdf | 1 | 0.0% | 81.0% | 34.0% | 154 KB | 156 KB, 4 s | 283 KB, 5 s |
| file_pdfjs_test.pdf | 5 | 0.6% | 99.7% | 99.5% | 147 KB | 129 KB, 5 s | 5281 KB, 9 s |
| perf_text_cff.pdf | 1 | 0.0% | 100.0% | 98.0% | 62 KB | 64 KB, 7 s | 286 KB, 9 s |

This is a small test on 12 pages, with OCRmyPDF 17.16.0 and Tesseract 5.3.4 on Linux. The files come from the [pdf.js test collection](https://github.com/mozilla/pdf.js/tree/master/test/pdfs). Repeat it with [`benchmarks/compare.py`](benchmarks/compare.py).

**Long files are quick**, because only a few pages must be read. In a 184-page document we generated, one page was enough to repair all 698,902 letters, in 10 seconds.

**It leaves healthy files alone.** We checked 400 files from the same collection. 223 had text that could be examined: 5 were reported as broken, and we confirmed that 4 of them really extract as nonsense. The fifth has no character map, which some viewers can work around and others can't. For 31 files the answer was "unclear", and nothing is changed then.

One of the finds is the well-known `tracemonkey.pdf`. Its chart labels copy as `!"#$!"#%`. After the repair they copy as `0% 10% 20%`.

## How it works

A PDF draws shapes by number: "draw shape 55, then shape 75". A small table in each font says that 55 means T and 75 means h. When the program that made the PDF leaves this table out or writes it wrong, the page still looks right, but nothing can read it.

1. ungarble notes which number is drawn where.
2. Tesseract reads a few pages as pictures.
3. Every word votes on what each number means. OCR makes mistakes, but the same number always draws the same shape, so the right letter wins. Joined letters such as "ffi" are handled too.
4. If a font's table disagrees with the vote, it gets a new table. Fonts that are fine stay as they are.
5. The pages that were read are drawn again before and after. If a single pixel differs, nothing is saved.

A letter that can't be read with confidence copies as `�`. You see that something is missing instead of getting a wrong letter.

## Limits

- **Scans** have no text to repair. Use [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF).
- **Languages:** English, German and Russian are tested. Arabic got 97% of its letters right in one short test, so check the result. Urdu Nastaliq, Hindi, Chinese, Japanese and Korean are not supported yet.
- **Rare letters** can be wrong when OCR misreads them every time. In our German sample, `Ä` became `A`.
- **Formulas, symbols and icons** are left alone.
- **Wrong spaces or reading order** are other problems, and stay as they are.
- Files that are protected or digitally signed are refused.
- Vertical text and fonts with special encodings are reported as unsupported.

## Command reference

| Option | What it does |
| --- | --- |
| `ungarble IN [OUT]` | Repairs `IN`. The default name for the result is `IN.fixed.pdf` |
| `--check` | Reports broken fonts and writes nothing |
| `--lang eng+deu` | Language of the text, as Tesseract names it |
| `--max-pages N` | Reads at most N pages |
| `--jobs N` | Reads N pages at the same time |
| `--json` | Prints the result as JSON |

Exit code `0` means the file is fine or was repaired, `1` means `--check` found broken text, and `2` means it could not tell or could not read the file.

## Similar tools

- [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF) is the right tool for scans.
- [pdf-cmap-fix](https://github.com/OpenPecha/pdf-cmap-fix) repairs Tibetan PDFs exactly, using the original font files.
- [pdf-missing-encoding-fixer-heb](https://github.com/arye000001-boop/pdf-missing-encoding-fixer-heb) repairs Hebrew PDFs in the browser.
- [ustapdf](https://github.com/ustapdf/ustapdf) has a repair tool that also uses OCR votes, inside a larger PDF toolbox.

## Contributing

The most useful thing you can send is a PDF that comes out wrong. Please [open an issue](https://github.com/naimatullah32/ungarble/issues), and don't attach private documents. To run the tests: `pip install -e ".[test]"`, then `pytest`.

MIT © [Niamat Ullah](https://github.com/naimatullah32)
