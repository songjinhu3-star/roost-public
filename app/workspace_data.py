"""Merge two in-memory CSV attachments; never resolve names as paths."""
import csv
import io
import re
from datetime import date
from decimal import Decimal, localcontext

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference

MAX_BYTES = 2 * 1024 * 1024  # per input
MAX_ROWS = 10000  # both inputs, before deduplication
MAX_COLUMNS = 64
MAX_CELLS = 100000  # both inputs, before deduplication
MAX_FIELD = 8192
MAX_OUTPUT = 8 * 1024 * 1024
_BAD_TEXT = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]')
_NUMBER = re.compile(r'[+-]?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z')


def _decode(item):
    if not isinstance(item, tuple) or len(item) != 2:
        raise ValueError('첨부는 (파일명, bytes) 쌍이어야 합니다.')
    name, raw = item
    if (not isinstance(name, str) or not 4 < len(name) <= 255 or
            not name.lower().endswith('.csv') or re.search(r'[/\\:\x00-\x1f]', name)):
        raise ValueError('경로 없는 CSV 파일명이 필요합니다.')
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError('CSV 입력 형식 또는 용량 제한을 확인하세요.')
    for encoding in ('utf-8-sig', 'cp949'):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError('UTF-8 또는 CP949 CSV만 지원합니다.')
    if _BAD_TEXT.search(text):
        raise ValueError('지원하지 않는 제어 문자가 있습니다.')
    return csv.reader(io.StringIO(text, newline=''), strict=True)


def _parse(first, second):
    columns = None
    rows = []
    counts = []
    try:
        for item in (first, second):
            reader = _decode(item)
            header = [c.strip() for c in next(reader, [])]
            if (not 1 <= len(header) <= MAX_COLUMNS or len(set(header)) != len(header)
                    or any(not c or len(c) > MAX_FIELD for c in header)):
                raise ValueError('비어 있거나 중복된 열 이름 또는 열 제한 초과입니다.')
            if columns is None:
                columns = header
            if set(columns) != set(header):
                raise ValueError('두 CSV의 열 이름이 일치해야 합니다.')
            order = [header.index(c) for c in columns]
            start = len(rows)
            for row in reader:
                if not row:  # ignore physical blank lines, not comma-separated empty cells
                    continue
                if len(row) != len(header) or any(len(v) > MAX_FIELD for v in row):
                    raise ValueError('열 개수 또는 셀 길이 제한을 확인하세요.')
                if len(rows) >= MAX_ROWS or (len(rows) + 1) * len(header) > MAX_CELLS:
                    raise ValueError('CSV 행 또는 셀 수 제한 초과입니다.')
                rows.append(tuple(row[i] for i in order))
            counts.append(len(rows) - start)
    except csv.Error as exc:
        raise ValueError('잘못된 CSV 형식입니다.') from exc
    return columns, rows, counts


def _profile(label, values):
    present = [v for v in values if v != '']
    # Ignore identifiers with leading zeros and nonstandard numeric formats.
    nums = [Decimal(v) for v in present if len(v.lstrip('+-').replace('.', '')) <= 15 and _NUMBER.fullmatch(v)]
    with localcontext() as ctx:
        ctx.prec = 48
        total = sum(nums, Decimal(0)).normalize()
    # Excel numbers only have 15 significant digits. Preserve larger totals as text.
    result = (float(total) if len(total.as_tuple().digits) <= 15 else format(total, 'f')) if nums else None
    return (label, len(present), len(values)-len(present), len(set(present)), len(nums), result)


def _write_row(ws, index, values):
    for col, value in enumerate(values, 1):
        cell = ws.cell(index, col, value)
        if isinstance(value, str):
            cell.data_type = 's'  # literal OOXML string, including formula-like headers


def _monthly(columns, rows, date_column, amount_column):
    if date_column not in columns or amount_column not in columns or date_column == amount_column:
        raise ValueError('서로 다른 날짜열과 금액열 이름을 모두 지정하세요.')
    if not rows:
        raise ValueError('월별 집계에 필요한 데이터 행이 없습니다.')
    di, ai = columns.index(date_column), columns.index(amount_column)
    totals = {}
    with localcontext() as ctx:
        ctx.prec = 48
        for n, row in enumerate(rows, 2):
            raw_date, amount = row[di], row[ai]
            try:
                if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', raw_date):
                    raise ValueError
                date.fromisoformat(raw_date)
            except ValueError:
                raise ValueError(f'병합 시트 {n}행: 유효한 YYYY-MM-DD 날짜가 필요합니다.') from None
            if not _NUMBER.fullmatch(amount) or len(amount.lstrip('+-').replace('.', '')) > 15:
                raise ValueError(f'병합 시트 {n}행: 15자리 이내의 십진 금액이 필요합니다.')
            month = raw_date[:7]
            totals[month] = totals.get(month, Decimal(0)) + Decimal(amount)
        records = [('월', '금액 합계')]
        for month, total in sorted(totals.items()):
            if len(total.normalize().as_tuple().digits) > 15:
                raise ValueError(f'{month} 합계가 Excel 숫자 정밀도 제한을 초과합니다.')
            records.append((month, float(total)))
    return records


def merge_csv_to_xlsx(first: tuple[str, bytes], second: tuple[str, bytes], *,
                      date_column: str | None = None, amount_column: str | None = None) -> tuple[str, bytes]:
    """Return (basename, XLSX bytes). Preserve first-seen order and exact CSV text.

    Headers are stripped and matched by name. Blank physical lines are skipped;
    empty fields remain blank. Summary counts/sums use deduplicated rows only.
    """
    columns, raw, counts = _parse(first, second)
    rows = list(pd.DataFrame(raw, columns=columns, dtype=object).drop_duplicates().itertuples(index=False, name=None))
    summary = [('열', '비어 있지 않음', '빈칸', '고유값(빈칸 제외)', '숫자 개수', '숫자 합계')]
    summary.extend(_profile(c, [r[i] for r in rows]) for i, c in enumerate(columns))
    stats = [('항목', '행 수'), ('첫 번째 입력', counts[0]), ('두 번째 입력', counts[1]),
             ('중복 제거', sum(counts)-len(rows)), ('병합 결과', len(rows))]
    book = Workbook()
    data = book.active
    data.title = '병합'
    profile = book.create_sheet('열별 집계')
    audit = book.create_sheet('검증')
    expected = ((data, [tuple(columns), *rows]), (profile, summary), (audit, stats))
    chart_specs = [(profile, len(summary), '열별 비어 있지 않은 값 수', 'H2')]
    if date_column is not None or amount_column is not None:
        months = _monthly(columns, rows, date_column, amount_column)
        monthly = book.create_sheet('월별 합계')
        expected += ((monthly, months),)
        chart_specs.append((monthly, len(months), '월별 금액 합계', 'D2'))
    for ws, records in expected:
        ws.freeze_panes = 'A2'
        for index, record in enumerate(records, 1):
            _write_row(ws, index, record)
    for ws, end, title, anchor in chart_specs:
        chart = BarChart()
        chart.title = title
        chart.add_data(Reference(ws, min_col=2, min_row=1, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=end))
        ws.add_chart(chart, anchor)
    buf = io.BytesIO()
    book.save(buf)
    if buf.tell() > MAX_OUTPUT:
        raise ValueError('출력 용량 제한 초과입니다.')
    buf.seek(0)
    check = load_workbook(buf, data_only=False)
    try:
        for ws, records in expected:
            restored = check[ws.title]
            if restored.max_row != len(records) or restored.max_column != len(records[0]):
                raise RuntimeError('XLSX 크기 재검증 실패')
            for actual, wanted in zip(restored.rows, records):
                if any(c.data_type == 'f' or c.value != (None if v == '' else v) for c, v in zip(actual, wanted)):
                    raise RuntimeError('XLSX 값 재검증 실패')
        for ws, end, _, _ in chart_specs:
            charts = check[ws.title]._charts
            if len(charts) != 1 or len(charts[0].series) != 1:
                raise RuntimeError('XLSX 차트 재검증 실패')
            s = charts[0].series[0]
            for ref, col in ((s.cat.numRef, 1), (s.val.numRef, 2)):
                if ref is None or ref.f != str(Reference(ws, min_col=col, min_row=2, max_row=end)):
                    raise RuntimeError('XLSX 차트 데이터 범위 재검증 실패')
    finally:
        check.close()
    return 'merged.xlsx', buf.getvalue()
