"""Exercise both CSV input modes through HTTP, mocking only the model run."""
import base64
import io
import json
import re

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app import desk_pi, study_workspace
from app.ai_chat import ModelRuntime
from app.store import Store


def test_csv_current_and_saved_ids_monthly_download(tmp_path, monkeypatch):
    store = Store(tmp_path)
    app = FastAPI()
    study_workspace.routes(app, ModelRuntime(store, catalog=lambda: [{'id':'offline', 'isDefault':True}]))
    samples = {'a.csv': b'day,amount\n2024-02-01,-2.5\n2024-01-15,10.1',
               'b.csv': b'amount,day\n10.1,2024-01-15\n0.2,2024-01-31'}
    modes = []

    def model(root, scope, prompt, model, imgs, cancelled, effort, tools):
        assert root == tmp_path
        args = dict(date_column='day', amount_column='amount')
        if not modes:
            assert [f['name'] for f in tools.current_files] == list(samples)
            modes.append('current')
        else:
            assert not tools.current_files
            listing = json.loads(tools('thread_attachment', {}, root)[0]['text'])
            ids = {f['name']: f['number'] for f in listing}
            assert set(ids) == set(samples) and ids['a.csv'] != ids['b.csv']
            args.update(first_id=ids['a.csv'], second_id=ids['b.csv'])
            modes.append('saved')
        result = tools('merge_csv', args, root)
        assert 'merged.xlsx' in result[0]['text']
        return '월별 집계 완료'

    monkeypatch.setattr(desk_pi, 'run', model)
    urls = []
    with TestClient(app) as client:
        params = dict(project='default', thread='ws-csv-http', model='offline')
        files = [dict(name=n, data=base64.b64encode(b).decode()) for n,b in samples.items()]
        for payload in [dict(question='첨부 CSV 두 개의 월별 합계', files=files), dict(question='같은 대화의 저장된 CSV로 다시 집계')]:
            reply = client.post('/api/study-workspace/ask', json={**params, **payload})
            assert reply.status_code == 200
            match = re.search(r'\[merged\.xlsx 다운로드\]\((/api/study-workspace/artifacts/[a-f0-9]{32})\)', reply.json()['answer'])
            assert match, reply.json()['answer']
            urls.append(match[1])
            download = client.get(match[1])
            assert download.status_code == 200 and 'merged.xlsx' in download.headers['content-disposition']
            wb = load_workbook(io.BytesIO(download.content))
            try:
                assert list(wb['월별 합계'].values) == [('월','금액 합계'), ('2024-01',10.3), ('2024-02',-2.5)]
                assert list(wb['검증'].values)[1:] == [('첫 번째 입력',2),('두 번째 입력',2),('중복 제거',1),('병합 결과',3)]
                chart, = wb['월별 합계']._charts
                series, = chart.series
                assert series.cat.numRef.f == "'월별 합계'!$A$2:$A$3"
                assert series.val.numRef.f == "'월별 합계'!$B$2:$B$3"
            finally:
                wb.close()
    assert modes == ['current','saved'] and len(set(urls)) == 2
    assert {r['name']:r['raw'] for r in store.all('SELECT name,raw FROM desk_originals')} == samples
