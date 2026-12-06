import io
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

from app import workspace_data as mod


def csv_attachment(text, encoding='utf-8'):
    return '첨부.csv', text.encode(encoding)


class WorkspaceDataTests(unittest.TestCase):
    def test_merge_reorder_counts_chart_and_encodings(self):
        a = csv_attachment('id,금액,메모\n001,0.1,"상품, A"\n001,0.1,"상품, A"\n002,0.2,\n', 'utf-8-sig')
        b = csv_attachment('금액,메모,id\n0.2,,002\n-2,"복수\n행",003\n', 'cp949')
        name, content = mod.merge_csv_to_xlsx(a, b)
        self.assertEqual(name, 'merged.xlsx')
        wb = load_workbook(io.BytesIO(content))
        self.addCleanup(wb.close)
        self.assertEqual(list(wb['병합'].values), [('id', '금액', '메모'), ('001', '0.1', '상품, A'), ('002', '0.2', None), ('003', '-2', '복수\n행')])
        self.assertEqual(list(wb['열별 집계'].values)[1:], [('id', 3, 0, 3, 0, None), ('금액', 3, 0, 3, 3, -1.7), ('메모', 2, 1, 2, 0, None)])
        self.assertEqual([r[1] for r in wb['검증'].values][1:], [3, 2, 2, 3])
        chart, = wb['열별 집계']._charts
        self.assertEqual(chart.series[0].val.numRef.f, "'열별 집계'!$B$2:$B$4")

    def test_text_not_formulas_or_excel_errors(self):
        values = ['=1+1', '+cmd', '-cmd', '@SUM(A1)', '\t=x', '#REF!']
        wb = load_workbook(io.BytesIO(mod.merge_csv_to_xlsx(csv_attachment('\n'.join(['=head', *values])), csv_attachment('=head'))[1]))
        self.addCleanup(wb.close)
        self.assertEqual([(r[0].value, r[0].data_type) for r in wb['병합'].rows], [(v, 's') for v in ['=head', *values]])
        self.assertEqual(wb['열별 집계']['A2'].data_type, 's')

    def test_header_only(self):
        wb = load_workbook(io.BytesIO(mod.merge_csv_to_xlsx(*[csv_attachment('id')] * 2)[1]))
        self.addCleanup(wb.close)
        self.assertEqual(wb['병합'].max_row, 1)
        self.assertEqual(list(wb['열별 집계'].values)[1], ('id', 0, 0, 0, 0, None))

    def test_reject_bad_input(self):
        for item in [('C:\\test.csv', b'id'), ('../a.csv', b'id'), ('a.txt', b'id'), ('a.csv', 'id'), ('a.csv', b'\xff'), ('a.csv', b'id\x00'), csv_attachment('a,a'), csv_attachment('id,'), csv_attachment('other'), csv_attachment('id\n"unclosed'), csv_attachment('id\na,b')]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                mod.merge_csv_to_xlsx(csv_attachment('id'), item)

    def test_input_and_output_limits(self):
        for limit, value, text in [('MAX_BYTES', 3, 'id\nx'), ('MAX_ROWS', 1, 'id\nx'), ('MAX_COLUMNS', 1, 'id,a'), ('MAX_CELLS', 3, 'id,a\nx,y'), ('MAX_FIELD', 2, 'id\nabc'), ('MAX_OUTPUT', 32, 'id')]:
            with self.subTest(limit=limit), patch.object(mod, limit, value), self.assertRaises(ValueError):
                mod.merge_csv_to_xlsx(*[csv_attachment(text)] * 2)

    def test_monthly_sorted_deduplicated_and_chart(self):
        a = csv_attachment('date,amount\n2024-02-29,-1.2\n2023-12-31,0.1')
        b = csv_attachment('amount,date\n0.2,2023-12-30\n-1.2,2024-02-29')
        wb = load_workbook(io.BytesIO(mod.merge_csv_to_xlsx(a, b, date_column='date', amount_column='amount')[1]))
        self.addCleanup(wb.close)
        ws = wb['월별 합계']
        self.assertEqual(list(ws.values), [('월', '금액 합계'), ('2023-12', 0.3), ('2024-02', -1.2)])
        series, = ws._charts[0].series
        self.assertEqual(series.cat.numRef.f, "'월별 합계'!$A$2:$A$3")
        self.assertEqual(series.val.numRef.f, "'월별 합계'!$B$2:$B$3")

    def test_invalid_monthly_data_and_options(self):
        hdr = csv_attachment('d,n')
        for row in ('2023-02-29,1', ',1', '20240229,1', '2024-01-01,', '2024-01-01,NaN', '2024-01-01,1e5', '2024-01-01,=2+3', '2024-01-01,1234567890123456'):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, '2행'):
                mod.merge_csv_to_xlsx(hdr, csv_attachment('d,n\n'+row), date_column='d', amount_column='n')
        for options in ({'date_column':'d'}, {'amount_column':'n'}, {'date_column':'d','amount_column':'missing'}, {'date_column':'d','amount_column':'d'}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                mod.merge_csv_to_xlsx(hdr, hdr, **options)
        with self.assertRaisesRegex(ValueError, '정밀도'):
            mod.merge_csv_to_xlsx(hdr, csv_attachment('d,n\n2024-01-01,999999999999999\n2024-01-02,2'), date_column='d', amount_column='n')
        with self.assertRaisesRegex(ValueError, '데이터 행'):
            mod.merge_csv_to_xlsx(hdr, hdr, date_column='d', amount_column='n')

    def test_exact_large_total(self):
        wb = load_workbook(io.BytesIO(mod.merge_csv_to_xlsx(csv_attachment('n\n999999999999999'), csv_attachment('n\n2'))[1]))
        self.addCleanup(wb.close)
        self.assertEqual(wb['열별 집계']['F2'].value, '1000000000000001')
