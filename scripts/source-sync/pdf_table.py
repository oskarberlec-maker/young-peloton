"""Words of a PDF calendar with their position on the page, in the order they were written.

Federations export calendars from a spreadsheet: the cells follow each other row by
row in the file, and the position tells which column a word (or an "X") is in. The
page layout alone does not: a cell of several lines is centred on its row.
"""
from collections import namedtuple
import html
import re

from pdf_evidence import run_pdftotext

Word = namedtuple('Word', 'x0 y0 x1 y1 text')
_PAGE = re.compile(r'<page\b[^>]*>(.*?)</page>', re.S)
_WORD = re.compile(r'<word xMin="(-?[\d.]+)" yMin="(-?[\d.]+)" xMax="(-?[\d.]+)" yMax="(-?[\d.]+)">(.*?)</word>', re.S)


def parse_words(markup):
    """Pages of `pdftotext -raw -bbox` output."""
    return [[Word(*(float(v) for v in m.groups()[:4]), html.unescape(m.group(5)).strip()) for m in _WORD.finditer(page)]
            for page in _PAGE.findall(markup)]


def pdf_markup(body):
    return run_pdftotext(body, '-raw', '-bbox', '-enc', 'UTF-8')


def middle(word):
    return (word.y0 + word.y1) / 2


def centre(word):
    return (word.x0 + word.x1) / 2


def cells(words, gap=5):
    """Consecutive words separated by ordinary spaces belong to one cell."""
    out = []
    for word in words:
        if out and -1 <= word.x0 - out[-1][-1].x1 <= gap and abs(middle(word) - middle(out[-1][-1])) <= 2:
            out[-1].append(word)
        else:
            out.append([word])
    return out


def joined(words):
    return ' '.join(w.text for w in words if w.text)
