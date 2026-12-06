"""Predictable A4 layout for editable study workbooks."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import RLock
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Flowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

import os

def korean_font():
    candidates = [os.environ.get("KOREAN_FONT", ""), "C:/Windows/Fonts/malgun.ttf", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf", "/usr/share/fonts/truetype/noto/NotoSansKR-Regular.ttf"]
    for path in candidates:
        if path and Path(path).exists():
            return path
    raise ValueError("한글 PDF 글꼴이 없습니다. KOREAN_FONT에 한글 TTF 경로를 설정하세요.")




WIDTH, HEIGHT = A4
MARGIN = 49
TEXT_WIDTH = WIDTH - 2*MARGIN - 12
INK = '#182D3A'
DIM = '#475E6C'
RULE = '#D7E3E7'
PANEL = '#EFF5F6'
ANSWER = '#EBF5F2'
ORANGE = '#A54D2D'
ACCENTS = ('#116663', '#265B88', '#5D487A', '#775638', '#38617A')
FONT_LOCK = RLock()


def fonts():
    with FONT_LOCK:
        if 'WorkbookText' not in pdfmetrics.getRegisteredFontNames():
            regular = Path(korean_font())
            bolds = [regular.with_name('malgunbd.ttf'), regular.with_name('NanumGothicBold.ttf'),
                     regular.with_name('NotoSansKR-Bold.ttf')]
            bold = next((p for p in bolds if p.is_file()), regular)
            symbol = regular.with_name('seguisym.ttf')
            pdfmetrics.registerFont(TTFont('WorkbookText', str(regular)))
            pdfmetrics.registerFont(TTFont('WorkbookBold', str(bold)))
            if symbol.is_file():
                pdfmetrics.registerFont(TTFont('WorkbookSymbols', str(symbol)))
            pdfmetrics.registerFontFamily('WorkbookText', normal='WorkbookText', bold='WorkbookBold')


def markup(text, font):
    import re

    glyphs = pdfmetrics.getFont(font).face.charWidths
    symbols = ('WorkbookSymbols' in pdfmetrics.getRegisteredFontNames()
               and pdfmetrics.getFont('WorkbookSymbols').face.charWidths)
    replacements = {'ₓ': ('sub', 'x'), 'ᵧ': ('sub', 'y'), 'ₜ': ('sub', 't'), 'ᵘ': ('super', 'u')}
    parts = []
    for char in text:
        if char in replacements:
            tag, value = replacements[char]
            parts.append(f'<{tag}>{value}</{tag}>')
        elif ord(char) not in glyphs and symbols and ord(char) in symbols:
            parts.append(f'<font name="WorkbookSymbols">{escape(char)}</font>')
        else:
            parts.append(escape(char))
    value = ''.join(parts)
    value = re.sub(r'\*\*([^*\n]+)\*\*', r'<b>\1</b>', value)
    value = re.sub(r'\^\{([^{}\n]+)\}', r'<super>\1</super>', value)
    value = re.sub(r'_\{([^{}\n]+)\}', r'<sub>\1</sub>', value)
    return value.replace('\n', '<br/>')


def para(text, size=11, color=INK, bold=False, leading=None, **style):
    font = 'WorkbookBold' if bold else 'WorkbookText'
    return Paragraph(markup(text, font), ParagraphStyle(
        'workbook', fontName=font, fontSize=size, leading=leading or size*1.51,
        textColor=HexColor(color), **style,
    ))


def panel(label, text, accent, fill=PANEL, size=11.1):
    table = Table([[[para(label, 9, accent, True), Spacer(1, 3), para(text, size)]]],
                  colWidths=[TEXT_WIDTH])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), HexColor(fill)),
        ('LEFTPADDING', (0, 0), (-1, -1), 13),
        ('RIGHTPADDING', (0, 0), (-1, -1), 13),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
    ]))
    return table


@lru_cache(maxsize=256)
def math_path(expression):
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    # Initialize and parse under a lock because mathtext keeps shared parser state.
    with FONT_LOCK:
        try:
            if '$' in expression or '\n' in expression:
                raise ValueError()
            path = TextPath((0, 0), '$' + expression + '$', size=17,
                            prop=FontProperties(math_fontfamily='stix'), usetex=False)
            bounds = path.get_extents()
            if not 0 < bounds.width < 6000 or not 0 < bounds.height < 160:
                raise ValueError()
        except (ValueError, TypeError, IndexError, RuntimeError) as error:
            raise ValueError('수식을 조판하지 못했어요. LaTeX 수식 한 줄씩 확인하세요. '
                             + expression[:150]) from error
    return path, bounds


class Equation(Flowable):
    def __init__(self, expression):
        super().__init__()
        self.path, self.bounds = math_path(expression)

    def wrap(self, width, height):
        self.width = width
        self.scale = min(1, (width - 24)/self.bounds.width)
        if self.scale < .67:
            raise ValueError('수식이 한 줄에 들어가지 않아요. 식을 두 단계로 나누세요.')
        self.height = self.bounds.height*self.scale + 10
        return self.width, self.height

    def draw(self):
        from matplotlib.path import Path as GlyphPath

        canvas, bounds, s = self.canv, self.bounds, self.scale
        canvas.translate((self.width-bounds.width*s)/2-bounds.x0*s, 5-bounds.y0*s)
        canvas.scale(s, s)
        outline = canvas.beginPath()
        current = (0, 0)
        for points, code in self.path.iter_segments(simplify=False):
            if code == GlyphPath.MOVETO:
                outline.moveTo(*points)
            elif code == GlyphPath.LINETO:
                outline.lineTo(*points)
            elif code == GlyphPath.CURVE3:
                a, b, x, y = points
                outline.curveTo((current[0]+2*a)/3, (current[1]+2*b)/3,
                                (x+2*a)/3, (y+2*b)/3, x, y)
            elif code == GlyphPath.CURVE4:
                outline.curveTo(*points)
            elif code == GlyphPath.CLOSEPOLY:
                outline.close()
                continue
            current = (points[-2], points[-1])
        canvas.setFillColor(HexColor(INK))
        canvas.drawPath(outline, fill=1, stroke=0, fillMode=1)


class Diagram(Flowable):
    """Vector diagrams use numerical coordinates and predefined visual styles."""

    def __init__(self, figure, accent, height):
        super().__init__()
        self.figure = figure
        self.accent = accent
        self.height = height

    def wrap(self, width, height):
        self.width = width
        return width, self.height

    def draw(self):
        canvas = self.canv
        count = len(self.figure['panels'])
        block = min(214, (self.width - (count-1)*24)/count)
        for i, panel_data in enumerate(self.figure['panels']):
            left = (self.width-count*block-(count-1)*24)/2 + i*(block+24)
            self.draw_panel(canvas, panel_data, left, block)

    def draw_panel(self, canvas, data, left, width):
        xmin, xmax, ymin, ymax = data['bounds']
        xspan, yspan = xmax-xmin, ymax-ymin
        drawing_height = self.height - 30
        s = min((width-26)/xspan, drawing_height/yspan)
        ox = left + (width-xspan*s)/2
        oy = 12+(drawing_height-yspan*s)/2

        def pt(x, y):
            return ox+(x-xmin)*s, oy+(y-ymin)*s

        canvas.setLineWidth(.65)
        canvas.setStrokeColor(HexColor('#829BA7'))
        x_axis = min(max(0, ymin), ymax)
        y_axis = min(max(0, xmin), xmax)
        if data['axes']:
            canvas.line(*pt(xmin, x_axis), *pt(xmax, x_axis))
            canvas.line(*pt(y_axis, ymin), *pt(y_axis, ymax))
        for series in data['series']:
            coords = [pt(*p) for p in series['points']]
            accent = self.accent if series['tone'] == 'primary' else ORANGE
            canvas.setStrokeColor(HexColor(accent))
            canvas.setFillColor(HexColor(PANEL if series['kind'] == 'area' else accent))
            canvas.setLineWidth(1.35)
            if series['kind'] == 'dots':
                for x, y in coords:
                    canvas.circle(x, y, 2.3, stroke=0, fill=1)
            else:
                path = canvas.beginPath()
                path.moveTo(*coords[0])
                for x, y in coords[1:]:
                    path.lineTo(x, y)
                if series['kind'] == 'area':
                    path.close()
                canvas.drawPath(path, stroke=1, fill=int(series['kind'] == 'area'))
        canvas.setFont('WorkbookText', 8)
        canvas.setFillColor(HexColor(DIM))
        if data['axes']:
            ax, ay = data['axes']
            x, y = pt(xmax, x_axis)
            canvas.drawString(x+3, y-2, ax)
            x, y = pt(y_axis, ymax)
            canvas.drawCentredString(x, y+3, ay)
        for mark in data['labels']:
            x, y = pt(mark['at'][0], mark['at'][1])
            label_width = pdfmetrics.stringWidth(mark['text'], 'WorkbookText', 8)
            x = max(left+1, min(x+3, left+width-label_width-1))
            canvas.drawString(x, min(y+3, self.height-15), mark['text'])
        if data['title']:
            title = para(data['title'], 8, DIM, True, alignment=1)
            _, height = title.wrap(width, 40)
            title.drawOn(canvas, left, self.height-height-1)


class Anchor(Flowable):
    def __init__(self, key, title):
        super().__init__()
        self.key, self.title = key, title

    def draw(self):
        self.canv.bookmarkPage(self.key)
        self.canv.addOutlineEntry(self.title, self.key)


def render(title, volume, index, total):
    fonts()
    accent = ACCENTS[(index-1) % len(ACCENTS)]
    out = BytesIO()
    document = SimpleDocTemplate(out, pagesize=A4, title=title, author='강의여백',
                                 leftMargin=MARGIN, rightMargin=MARGIN, topMargin=57, bottomMargin=51)
    story = [Spacer(1, 229), para('문항과 해설', 17, INK, True), Spacer(1, 10)]
    rows = []
    for i, problem in enumerate(volume['problems'], 1):
        heading = para(problem['title'], 10.6, INK, True)
        head = Paragraph(f'<link href="#problem-{i}">{heading.text}</link>', heading.style)
        rows.append([para(f'{i:02}', 9.5, accent, True), para(problem['section'], 9, DIM), head])
    toc = Table(rows, colWidths=[35, 72, TEXT_WIDTH-107], hAlign='LEFT')
    toc.setStyle(TableStyle([
        ('LINEABOVE', (0, 0), (-1, -1), .5, HexColor(RULE)),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(toc)
    for i, problem in enumerate(volume['problems'], 1):
        story.extend(problem_flow(problem, i, accent, volume['style']))

    def first_page(canvas, _):
        canvas.setFillColor(HexColor('#122E3A'))
        canvas.rect(0, HEIGHT-271, WIDTH, 271, stroke=0, fill=1)
        canvas.setFillColor(HexColor('#9DCCCA'))
        canvas.rect(MARGIN+6, HEIGHT-79, 30, 3, stroke=0, fill=1)
        meta = f'{title}  /  {index}권' if total > 1 else title
        top = draw_cover_text(canvas, meta, HEIGHT-98, 11, '#BCE0DD', True) - 12
        size = 32 if len(volume['title']) <= 27 else 24
        top = draw_cover_text(canvas, volume['title'], top, size, '#FFFFFF', True) - 9
        if volume['summary']:
            draw_cover_text(canvas, volume['summary'], top, 10.5, '#E4F0F1')
        frame(canvas, accent, volume['title'], header=False)

    document.build(story, onFirstPage=first_page,
                   onLaterPages=lambda canvas, _: frame(canvas, accent, volume['title']))
    return out.getvalue()


def problem_flow(problem, i, accent, style):
    body = style['body_size']
    head = [
        Anchor(f'problem-{i}', problem['title']),
        para(problem['section'], 9.4, accent, True),
        para(f"{i:02}  {problem['title']}", 22, INK, True, leading=31),
        Spacer(1, 9), panel('필수 개념', problem['concept'], accent, size=body),
        Spacer(1, 8), panel('문제', problem['prompt'], accent, size=body+.3),
    ]
    result = [PageBreak(), KeepTogether(head)]
    result.extend(Equation(expr) for expr in problem['equations'])
    if problem['figure']:
        result.append(KeepTogether([Spacer(1, 6), Diagram(problem['figure'], accent, style['figure_height']),
                                    para(problem['figure']['caption'], 9, DIM)]))
    result.extend([Spacer(1, 9), para('풀이', 14, accent, True, keepWithNext=True)])
    steps = []
    for number, step in enumerate(problem['steps'], 1):
        steps.append(KeepTogether([
            Spacer(1, 4), para(f"{number:02}   {step['title']}", 10.7, INK, True),
            para(step['text'], body, leftIndent=20),
            *[Equation(expr) for expr in step['equations']],
        ]))
    result.extend(steps)
    final = [Spacer(1, 9), panel('답', problem['answer'], accent, ANSWER, body), Spacer(1, 7),
             para('**실수 점검**  ' + problem['pitfall'], 9.5, DIM)]
    if problem['citations']:
        final.extend([Spacer(1, 6), para('**출처**  ' + ' · '.join(problem['citations']), 8.5, DIM)])
    return result + [KeepTogether(final)]


def draw_cover_text(canvas, value, top, size, color, bold=False):
    line = para(value, size, color, bold)
    _, height = line.wrap(TEXT_WIDTH, 170)
    line.drawOn(canvas, MARGIN+6, top-height)
    return top-height


def frame(canvas, accent, title, header=True):
    canvas.setStrokeColor(HexColor(RULE))
    canvas.setLineWidth(.6)
    if header:
        draw_cover_text(canvas, title, HEIGHT-24, 9, accent, True)
        canvas.line(MARGIN+6, HEIGHT-46, WIDTH-MARGIN-6, HEIGHT-46)
    canvas.line(MARGIN+6, 43, WIDTH-MARGIN-6, 43)
    canvas.setFont('WorkbookText', 8)
    canvas.setFillColor(HexColor(DIM))
    canvas.drawString(MARGIN+6, 28, '강의여백')
    canvas.drawRightString(WIDTH-MARGIN-6, 28, str(canvas.getPageNumber()))

