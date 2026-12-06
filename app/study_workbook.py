"""Validate and package authored exercise workbooks before file delivery."""
from io import BytesIO
import json
import math
import re
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import pymupdf
from PIL import Image

from . import workbook_layout, workbook_sources

MAX_PROBLEMS = 60
MAX_PAGES = 100
MAX_PDF_BYTES = 24 * 1024 * 1024
FORMAT = 'workbook'


class WorkbookToolError(ValueError):
    """An actionable, user-safe error the Pi client can report to the model."""


GUIDE = """권별 목차·문항별 단계 풀이가 적합할 때 선택하는 문제집 조판 도구는 make_document의 type:"workbook"이다. 문서 목적에 맞춰 일반 블록 PDF 또는 사용 가능한 Python 작업대의 자유 조판도 선택할 수 있다.
강의 전 범위면 먼저 course_catalog()로 자료 목록을 확인하고 각 절에 문항을 배분한다. course_read(file:자료 ID,start:시작,end:끝)로 한 번에 최대 4쪽/구간을 읽는다. course_search는 교수 강조점과 관련 PDF를 찾는 데 쓴다. 확인한 범위만 인용한다.
desk_file에 JSON 원고를 저장한다. 형식: {"type":"workbook","title":"대학수학 문제집","coverage":"all_materials","volumes":[{"title":"곡면과 미분","summary":"이 권에서 연습할 내용","problems":[{"section":"11.6","title":"포물기둥면의 단면","concept":"풀이 전에 필요한 개념","prompt":"완결된 문제","equations":["z=x^2"],"steps":[{"title":"핵심 발상","text":"왜 이 접근을 택하는지 설명"},{"title":"계산과 검산","text":"중간 단계와 검산을 적는다.","equations":["x=\\\\pm2"]}],"answer":"최종 답","pitfall":"흔한 실수와 피하는 법","sources":[{"file":"자료 ID","start":14,"end":14}],"figure":{"caption":"그림을 풀이와 연결하는 설명","panels":[{"title":"단면","bounds":[-2,2,0,4],"axes":["x","z"],"series":[{"kind":"line","points":[[-2,4],[-1,1],[0,0],[1,1],[2,4]]}],"labels":[{"at":[0.8,3],"text":"z = x²"}]}]}}]}]}.
equations는 선택이고 한 항목에 LaTeX 식 한 줄을 적는다. 예: JSON 문자열 "\\\\int_0^1 x^2\\\\,dx=\\\\frac{1}{3}". $ 구분자는 쓰지 않는다. 본문은 한국어로, x²·≤처럼 자연스러운 표기로 작성한다. 식을 기호가 있는 텍스트 그림으로 흉내 내지 않는다.
figure는 선택이다. 단면, 적분 경계, 벡터처럼 그림으로 발상을 설명할 수 있는 문항에는 적극 사용한다. 패널 1~2개, series kind는 line, area(닫힌 다각형), dots, tone은 primary 또는 highlight. 도형 점과 라벨은 bounds 안에 두고 라벨끼리 띄운다.
여러 권 요청이면 volumes에 권 수대로 원고를 넣는다. 앱에서 PDF별로 조판해 ZIP으로 전달한다. coverage:"all_materials"는 업로드 강의 PDF 전 범위를 요청한 경우에만 지정하고 여러 과목이 열려 있으면 course에 해당 과목명을 쓴다. 첨부·일반 주제처럼 과목 출처가 없으면 sources 생략 가능.
최소 두 단계로 풀이하되, 상세 해설 요청이면 중간 식과 논리를 생략하지 않는다. 검산하고 확인 가능한 교수의 시험 언급만 표기한다. make_document가 반환한 자동 검사 결과와 전체 페이지 미리보기를 보고 오류를 고친다. 더 크게 볼 땐 preview_pdf(page:통합 쪽 번호)를 호출한다.
조판 조정은 최상위 style의 body_size(10–13pt)와 figure_height(98–170pt)로 설정한다. 각 권에도 style을 지정해 덮어쓸 수 있다.
이전 문제집 수정이면 previous_pdf로 저장 원고를 읽는다. 원고 경로가 반환되면 desk_file로 읽어 필요한 부분만 수정한다. make_document(previous:true)로 새 판을 만들고 기존 문항·권 구성을 사용자 요청에 맞게 유지한다. 링크는 앱이 붙인다."""


def string(value, field, limit, optional=False):
    if value is None and optional:
        return ''
    if not isinstance(value, str) or len(value) > limit or (not value.strip() and not optional):
        raise ValueError(f'{field} 항목은 최대 {limit}자까지 작성하세요.')
    value = value.strip()
    if any(ord(c) < 32 and c not in '\n\t' for c in value) or '\ufffd' in value:
        raise ValueError(f'{field}에 읽을 수 없는 문자가 포함됐어요.')
    return value


def items(value, minimum, maximum, field):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError(f'{field} 개수를 {minimum}~{maximum}개로 맞춰 주세요.')
    return value


def object_value(value, field):
    if not isinstance(value, dict):
        raise ValueError(f'{field} 항목은 JSON 객체로 작성하세요.')
    return value


def formulas(data):
    return [string(x, '수식', 235) for x in items(data.get('equations', []), 0, 3, '수식')]


def coordinates(values, count, field):
    values = items(values, count, count, field)
    if any(type(x) not in (int, float) or abs(x) > 1e6 or not math.isfinite(x) for x in values):
        raise ValueError(f'{field}에는 유한한 숫자를 넣으세요.')
    return values


def diagram(value):
    if value is None:
        return None
    value = object_value(value, '그림')
    panels = []
    for panel in items(value.get('panels'), 1, 2, '그림 패널'):
        panel = object_value(panel, '그림 패널')
        x0, x1, y0, y1 = bounds = coordinates(panel.get('bounds'), 4, '그림 범위')
        if x1-x0 < 1e-6 or y1-y0 < 1e-6:
            raise ValueError('그림 범위는 [x최소,x최대,y최소,y최대]입니다.')

        def point(data):
            x, y = coordinates(data, 2, '그림 좌표')
            if not x0 <= x <= x1 or not y0 <= y <= y1:
                raise ValueError('그림의 점과 라벨을 bounds 안에 두세요.')
            return x, y

        axes = [string(x, '축 이름', 8) for x in items(panel.get('axes', []), 0, 2, '축 이름')]
        if len(axes) == 1:
            raise ValueError('축 이름을 두 개 쓰거나 axes를 생략하세요.')
        series = []
        for line in items(panel.get('series'), 1, 12, '그림 선과 점'):
            line = object_value(line, '그림 선과 점')
            kind = line.get('kind')
            tone = line.get('tone', 'primary')
            if kind not in ('line', 'area', 'dots') or tone not in ('primary', 'highlight'):
                raise ValueError('그림 종류와 강조 색을 확인하세요.')
            points = items(line.get('points'), {'line':2, 'area':3, 'dots':1}[kind], 180, '그림 점')
            series.append({'kind':kind,'tone':tone,'points':[point(p) for p in points]})
        labels = []
        for mark in items(panel.get('labels', []), 0, 10, '그림 라벨'):
            mark = object_value(mark, '그림 라벨')
            labels.append({'at':point(mark.get('at')), 'text':string(mark.get('text'), '그림 라벨', 21)})
        panels.append({'title':string(panel.get('title'), '패널 제목', 25, True),
                       'bounds':bounds,'axes':axes,'series':series,'labels':labels})
    return {'caption':string(value.get('caption'), '그림 설명', 185), 'panels':panels}


def citations(problem, catalog, used):
    result = []
    for source in items(problem.get('sources', []), 0, 5, '문항 출처'):
        source = object_value(source, '문항 출처')
        file = string(source.get('file'), '강의자료 ID', 100)
        entry = catalog.get(file)
        start = source.get('start')
        end = source.get('end', start)
        if not entry:
            raise ValueError('출처에 이 대화에서 사용할 수 없는 강의자료 ID가 있어요.')
        if type(start) is not int or type(end) is not int or not 1 <= start <= end <= entry['total']:
            raise ValueError(f"출처 범위를 확인하세요. {entry['name']}은 1~{entry['total']}{entry['unit']}입니다.")
        used.add(file)
        result.append(workbook_sources.label(entry, start, end))
    return result


def layout_settings(raw, defaults):
    if raw is None:
        return dict(defaults)
    raw = object_value(raw, '조판 설정')
    result = dict(defaults)
    for key, low, high in (('body_size', 10, 13), ('figure_height', 98, 170)):
        if key in raw:
            number = raw[key]
            if type(number) not in (int, float) or not low <= number <= high:
                raise ValueError(f'조판 설정 {key}는 {low}~{high} 사이로 입력하세요.')
            result[key] = number
    return result


def prepare(draft, catalog, previous_catalog):
    valid_sources = {**previous_catalog, **catalog}
    title = string(draft.get('title'), '문제집 제목', 72)
    coverage = draft.get('coverage')
    if coverage not in (None, '', 'all_materials'):
        raise ValueError('coverage 값은 all_materials이거나 생략해야 합니다.')
    volumes = []
    style = layout_settings(draft.get('style'), {'body_size':10.8, 'figure_height':111})
    total = 0
    used = set()
    for volume in items(draft.get('volumes'), 1, 5, '권'):
        volume = object_value(volume, '권')
        name = string(volume.get('title'), '권 제목', 48)
        summary = string(volume.get('summary'), '권 소개', 100, True)
        problems = []
        raw_problems = items(volume.get('problems'), 1, 25, '권별 문항')
        total += len(raw_problems)
        if total > MAX_PROBLEMS:
            raise ValueError(f'문제집 한 묶음에는 최대 {MAX_PROBLEMS}문항을 담을 수 있어요.')
        for p in raw_problems:
            p = object_value(p, '문항')
            steps = []
            for step in items(p.get('steps'), 2, 9, '풀이 단계'):
                step = object_value(step, '풀이 단계')
                steps.append({
                    'title':string(step.get('title'), '풀이 단계 제목', 60),
                    'text':string(step.get('text'), '단계 해설', 950),
                    'equations':formulas(step),
                })
            problems.append({
                'section':string(p.get('section'), '단원', 28, True),
                'title':string(p.get('title'), '문항 제목', 72),
                'concept':string(p.get('concept'), '필수 개념', 315),
                'prompt':string(p.get('prompt'), '문제', 600),
                'equations':formulas(p),
                'steps':steps,
                'answer':string(p.get('answer'), '답', 350),
                'pitfall':string(p.get('pitfall'), '실수 점검', 220),
                'citations':citations(p, valid_sources, used),
                'figure':diagram(p.get('figure')),
            })
        volumes.append({'title':name, 'summary':summary, 'problems':problems,
                        'style':layout_settings(volume.get('style'), style)})
    if coverage == 'all_materials':
        target = string(draft.get('course'), '과목명', 150, True)
        material = {key:entry for key,entry in (previous_catalog or catalog).items()
                    if entry['kind'] == 'material'}
        courses = {entry['course'] for entry in material.values()}
        if not target and len(courses) == 1:
            target = next(iter(courses))
        if target not in courses:
            raise ValueError('전 범위 문제집을 만드는 과목명을 course에 입력하세요.')
        missing = [entry['name'] for key,entry in material.items()
                   if entry['course'] == target and key not in used]
        if missing:
            raise ValueError('전 범위 원고에서 빠진 강의 PDF를 확인하세요. ' + ', '.join(missing)[:550])
    return title, volumes, {key:valid_sources[key] for key in sorted(used)}


def audit(raw, minimum_pages):
    if len(raw) > MAX_PDF_BYTES:
        raise ValueError('PDF 용량이 너무 큽니다. 문항을 나눠 주세요.')
    tiles = []
    with pymupdf.open(stream=raw, filetype='pdf') as pdf:
        if not minimum_pages <= len(pdf) <= MAX_PAGES:
            raise ValueError('조판된 페이지 수를 확인해 주세요.')
        if len(pdf.get_toc()) != minimum_pages - 1:
            raise ValueError('문항과 목차가 일치하지 않습니다.')
        embedded = set()
        for page in pdf:
            for font in page.get_fonts():
                xref = font[0]
                if xref not in embedded and pdf.extract_font(xref)[3]:
                    embedded.add(xref)
            text = page.get_text('blocks')
            if not text or any('\ufffd' in block[4] or block[0] < 26 or block[1] < 16
                               or block[2] > page.rect.width-18 or block[3] > page.rect.height-16
                               for block in text if block[6] == 0):
                raise ValueError(f'{page.number+1}쪽의 글꼴 또는 여백을 확인해 주세요.')
            pix = page.get_pixmap(matrix=pymupdf.Matrix(.6, .6), alpha=False)
            tile = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
            tile.thumbnail((150, 214))
            tiles.append(tile)
        if not embedded:
            raise ValueError('열람 환경에 관계없이 한글을 표시할 내장 글꼴이 필요합니다.')
    cols = min(len(tiles), 6)
    sheet = Image.new('RGB', (cols*156, ((len(tiles)+cols-1)//cols)*220), '#DCE6EA')
    for i, tile in enumerate(tiles):
        sheet.paste(tile, (i%cols*156+3, i//cols*220+3))
    buffer = BytesIO()
    sheet.save(buffer, format='PNG')
    return len(tiles), buffer.getvalue()


def filename(name, fallback):
    return re.sub(r'[^-\w .]', '_', name)[:70].strip(' ._') or fallback


def build(draft, source_catalog, previous_catalog=None):
    title, volumes, used = prepare(draft, source_catalog, previous_catalog or {})
    files, reviews, counts = [], [], []
    for i, volume in enumerate(volumes, 1):
        raw = workbook_layout.render(title, volume, i, len(volumes))
        count, review = audit(raw, len(volume['problems'])+1)
        name = filename(f"{i:02} {volume['title']}", f'문제집 {i}') + '.pdf'
        files.append((name, raw))
        counts.append({'volume':volume['title'], 'pages':count, 'problems':len(volume['problems'])})
        reviews.append(review)
    if sum(count['pages'] for count in counts) > MAX_PAGES:
        raise ValueError('한 번에 100쪽까지 만들 수 있어요. 권이나 문항을 나눠 주세요.')
    if len(files) == 1:
        data = files[0][1]
        ext = '.pdf'
    else:
        buffer = BytesIO()
        with ZipFile(buffer, 'w', ZIP_DEFLATED) as archive:
            for name, raw in files:
                archive.writestr(name, raw)
        data = buffer.getvalue()
        ext = '.zip'
    name = filename(title, '문제집') + ext
    record = json.dumps({'doc':draft, 'version':1, 'course_files':used, 'counts':counts}, ensure_ascii=False)
    return (uuid4().hex, name, data), record, counts, reviews


def page_image(raw, name, page=1):
    """Use global 1-indexed page numbers across the ordered PDFs of a workbook."""
    if type(page) is not int or page < 1:
        raise ValueError('미리볼 쪽 번호를 확인하세요.')
    if name.endswith('.zip'):
        with ZipFile(BytesIO(raw)) as archive:
            return raster([archive.read(n) for n in archive.namelist()], page)
    return raster([raw], page)


def raster(files, page):
    offset = 0
    for index, raw in enumerate(files, 1):
        with pymupdf.open(stream=raw, filetype='pdf') as pdf:
            if page <= offset+len(pdf):
                local = page-offset
                target = pdf[local-1]
                pixmap = target.get_pixmap(matrix=pymupdf.Matrix(1.3, 1.3), alpha=False)
                return f'{index}권 {local}/{len(pdf)}쪽', pixmap.tobytes('png')
            offset += len(pdf)
    raise ValueError(f'총 {offset}쪽 중에서 미리볼 쪽을 선택하세요.')

