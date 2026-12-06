from io import BytesIO
import json
from zipfile import ZipFile

import pymupdf
import pytest

from app import basic_tools, pdf_versions, workbook_sources
from app.pi_learning import Tools
from app.store import Store
from app.study_workbook import WorkbookToolError


def test_workbook_bundle_keeps_editable_draft_and_verifies_every_pdf(tmp_path):
    store = Store(tmp_path / 'data')
    store.execute('CREATE TABLE desk_turns(project TEXT, thread TEXT)', ())
    from fastapi import FastAPI
    basic_tools.install(FastAPI(), store)
    pdf_versions.install(store)
    store.execute("INSERT INTO desk_turns VALUES('project','thread')", ())
    problem = {
        'section': '14.2', 'title': '삼각형의 적분 경계', 'concept': '선분의 끝을 읽는다.',
        'prompt': '단위 삼각형의 넓이를 구하라.',
        'equations': [r'\int_0^1 (1-x)\,dx'],
        'steps': [
            {'title': '영역 확인', 'text': 'y는 0과 1 − x 사이이다.'},
            {'title': '계산', 'text': '원시함수에 두 끝을 대입한다.',
             'equations': [r'1-\frac{1}{2}=\frac{1}{2}']},
        ],
        'answer': '넓이는 1/2이다.', 'pitfall': '삼각형 바깥까지 적분하지 않는다.',
        'figure': {'caption': '색칠된 부분이 적분 범위다.', 'panels': [{
            'bounds': [-.1, 1.2, -.1, 1.2], 'axes': ['x', 'y'],
            'series': [{'kind': 'area', 'points': [[0, 0], [0, 1], [1, 0]]}],
        }]},
    }
    draft = {'type': 'workbook', 'title': '대학수학', 'volumes': [
        {'title': '이중적분', 'problems': [problem]},
        {'title': '영역 읽기', 'problems': [problem]},
    ]}
    path = tmp_path / 'workbook.json'
    path.write_text(json.dumps(draft, ensure_ascii=False), 'utf-8')
    tools = Tools(store, 'project', 'thread', [], [], [], lambda _: None)
    result = tools('make_document', {'file':path.name}, tmp_path)
    assert len(result) == 3 and all(item['type'] == 'image' for item in result[1:])
    answer, artifact, record = tools.deliver('완성했어요.')
    assert '4쪽을 자동 렌더링' in answer
    artifact_id, name, raw = artifact
    assert name.endswith('.zip')
    with ZipFile(BytesIO(raw)) as archive:
        assert len(archive.namelist()) == 2 and archive.testzip() is None
        for file in archive.namelist():
            with pymupdf.open(stream=archive.read(file), filetype='pdf') as pdf:
                assert len(pdf) == 2 and pdf[0].get_links()[0]['page'] == 1
                assert '실수 점검' in pdf[1].get_text()
                assert sum(len(path["items"]) > 8 for path in pdf[1].get_drawings()) >= 2
    assert '2권 2/2쪽' in tools('preview_pdf', {'page':4}, tmp_path)[0]['text']

    store.execute('INSERT INTO desk_artifacts VALUES(?,1,?,?)', artifact)
    store.execute('INSERT INTO desk_pdf_edits VALUES(?,?)', (artifact_id, record))
    revised = Tools(store, 'project', 'thread', [], [], [], lambda _: None)
    loaded = revised('previous_pdf', {}, tmp_path)
    assert json.loads(loaded[0]['text'])['원고'] == draft
    draft['volumes'][0]['problems'][0]['pitfall'] = '적분한계를 그림과 비교한다.'
    draft['volumes'][0]['style'] = {'figure_height':150}
    path.write_text(json.dumps(draft, ensure_ascii=False), 'utf-8')
    revised('make_document', {'file':path.name, 'previous':True}, tmp_path)
    assert json.loads(revised.record)['doc'] == draft
    assert revised.art[0] != artifact_id
