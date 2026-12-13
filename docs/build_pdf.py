"""Render the project's technical Markdown into an embedded-font A4 PDF.

Install once: python -m pip install reportlab
Run: python docs/build_pdf.py
"""

from html import escape
from pathlib import Path
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Preformatted, HRFlowable

ROOT = Path(__file__).resolve().parent
FONT = Path('/System/Library/Fonts/STHeiti Medium.ttc')
if not FONT.exists():
    raise SystemExit('Missing macOS STHeiti font; set FONT to an installed CJK TrueType font')
pdfmetrics.registerFont(TTFont('CJK', str(FONT), subfontIndex=0))

base = ParagraphStyle('body', fontName='CJK', fontSize=9.5, leading=16,
                      textColor=colors.HexColor('#243447'), spaceAfter=7,
                      wordWrap='CJK', splitLongWords=True)
title = ParagraphStyle('title', parent=base, fontSize=20, leading=29,
                       textColor=colors.HexColor('#123c5a'), spaceAfter=18)
h2 = ParagraphStyle('section', parent=base, fontSize=14, leading=22,
                    textColor=colors.HexColor('#176b86'), spaceBefore=17,
                    spaceAfter=8, keepWithNext=True)
h3 = ParagraphStyle('subsection', parent=base, fontSize=11.5, leading=19,
                    textColor=colors.HexColor('#176b86'), spaceBefore=12,
                    keepWithNext=True)
code_style = ParagraphStyle('code', fontName='Courier', fontSize=7.2, leading=10,
                            leftIndent=9, spaceAfter=3,
                            textColor=colors.HexColor('#172d3d'))


def text_markup(text):
    text = escape(text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    text = re.sub(r'`([^`]+)`', r'<font color="#086589">\1</font>', text)
    return text


def add_code(story, lines):
    story.append(HRFlowable(width='100%', thickness=0.5, color=colors.lightgrey,
                            spaceBefore=5, spaceAfter=5))
    for line in lines:
        # Preformatted preserves diagram alignment while wrapping long commands.
        parts = simpleSplit(line.expandtabs(4), 'Courier', 7.2, A4[0] - 100) or [' ']
        for part in parts:
            story.append(Preformatted(part or ' ', code_style))
    story.append(Spacer(1, 6))


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont('CJK', 8)
    canvas.setFillColor(colors.HexColor('#607a89'))
    canvas.drawString(44, 27, 'Zynq-7020 × MiniMind2-Small｜技術文檔')
    canvas.drawRightString(A4[0] - 44, 27, f'{doc.page}')
    canvas.restoreState()


def main():
    source = ROOT / 'technical-guide-zh-TW.md'
    output = ROOT / 'technical-guide-zh-TW.pdf'
    story, code = [], None
    for raw in source.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if line.startswith('```'):
            if code is None:
                code = []
            else:
                add_code(story, code)
                code = None
            continue
        if code is not None:
            code.append(raw)
        elif line.startswith('# '):
            story.append(Paragraph(text_markup(line[2:]), title))
        elif line.startswith('## '):
            story.append(Paragraph(text_markup(line[3:]), h2))
        elif line.startswith('### '):
            story.append(Paragraph(text_markup(line[4:]), h3))
        elif line.startswith('|') and line.endswith('|'):
            if re.fullmatch(r'[|\s:-]+', line):
                continue
            cells = [c.strip() for c in line.strip('|').split('|')]
            story.append(Paragraph(text_markup(' · '.join(cells)), base))
        elif line:
            story.append(Paragraph(text_markup(line), base))
        else:
            story.append(Spacer(1, 4))
    if code is not None:
        raise ValueError('Unclosed Markdown code block')
    doc = SimpleDocTemplate(str(output), pagesize=A4, rightMargin=44,
                            leftMargin=44, topMargin=44, bottomMargin=48,
                            title='Zynq-7020 × MiniMind2-Small 技術文檔',
                            author='Zynq MiniMind project')
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(output)


if __name__ == '__main__':
    main()
