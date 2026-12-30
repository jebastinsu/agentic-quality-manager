"""Render the draft manuscript PDF. Optional dependency: reportlab."""
import html
from pathlib import Path
import re

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

ROOT = Path(__file__).resolve().parents[1]


def inline(text):
    text = html.escape(text).replace('’', "'").replace('–', '-').replace('—', '-')
    def link(match):
        label, target = match.groups()
        if target.startswith('https://'):
            return f'<link href="{target}" color="black"><u>{label}</u></link>'
        return label
    text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', link, text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    return text


def footer(canvas, doc):
    canvas.setFont('Helvetica',8)
    canvas.drawString(54,32,'Draft technical report | Author review pending')
    canvas.drawRightString(558,32,str(doc.page))


def main():
    output = ROOT/'research/manuscript.pdf'
    normal = ParagraphStyle('body',fontName='Times-Roman',fontSize=11,leading=14,spaceAfter=8)
    title = ParagraphStyle('title',fontName='Helvetica-Bold',fontSize=19,leading=23,spaceAfter=14)
    heading = ParagraphStyle('heading',fontName='Helvetica-Bold',fontSize=12,leading=15,spaceBefore=10,spaceAfter=6,keepWithNext=True)
    reference = ParagraphStyle('reference',fontName='Times-Roman',fontSize=9,leading=11,spaceAfter=3)
    story=[]
    def append_references():
        story.append(Paragraph('References',heading))
        bib=(ROOT/'research/references.bib').read_text()
        for entry in re.split(r'(?m)^@',bib)[1:]:
            def field(name):
                match=re.search(r'^  '+name+r'=\{(.*)\},?$',entry,re.M)
                return match.group(1) if match else ''
            authors=field('author').replace('{\\"u}','u').replace("{\\'e}",'e')
            record=authors+'. '+field('title')+'. '+(field('booktitle') or field('journal') or 'arXiv preprint')+', '+field('year')+'. '
            url=field('url')
            story.append(Paragraph(inline(record+f'[Source]({url})'),reference))
    for block in (ROOT/'research/manuscript.md').read_text().strip().split('\n\n'):
        if block.startswith('## Disclosure'):
            append_references()
        style=normal
        if block.startswith('# '):
            block=block[2:]; style=title
        elif block.startswith('## '):
            block=block[3:]; style=heading
        story.append(Paragraph(inline(block.replace('\n',' ')),style))
    doc=SimpleDocTemplate(str(output),pagesize=letter,rightMargin=54,leftMargin=54,topMargin=50,bottomMargin=50,title='Implementation Blind Test Planning for Agentic Functional Change Review',author='Jebastin Sudhagar Dhanasinghrajan')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    print(output)


if __name__ == '__main__': main()
