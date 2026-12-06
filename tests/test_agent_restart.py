"""Exercise the production lifespan across a hard process exit, using a local model stub."""
import os
from pathlib import Path
import subprocess
import sys
import uuid


def test_restart_after_checkpoint(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, NOTES_DATA_DIR=str(tmp_path/"classroom"), ROOST_DATA_DIR=str(tmp_path/"roost"), RUN_ID=str(uuid.uuid4()))
    program = r"""
import os, sys, time
from pathlib import Path
from fastapi.testclient import TestClient
from app import main, desk_pi
app = main.app
main.ROOT = Path(os.environ['NOTES_DATA_DIR'])  # isolate the desktop supervisor PID marker
app.state.models.catalog = lambda: [{'id':'gpt-test','isDefault':True}]
first = sys.argv[1] == 'first'
def model(root, owner, prompt, model, images, cancelled, effort, tools):
    if first:
        draft=Path(root)/'sample.json'
        draft.write_text('{"type":"xlsx","title":"sample","rows":[["one","two"]]}')
        tools('make_document',{'file':draft.name},draft.parent)
        tools('work_checkpoint' , {'note':'verified pages 1-3'}, None)
        os._exit(23)
    assert 'verified pages 1-3' in prompt
    assert tools.art and tools.art[1].endswith(".xlsx")
    return 'finished page 4'
desk_pi.run = model
url = '/api/study-workspace/runs/' + os.environ['RUN_ID']
with TestClient(app,headers={'X-Notes-Client':'local'}) as client:
    if first:
        client.post(url,json={'thread':'ws-restart','question':'finish document'})
    for i in range(100):
        row = client.get(url).json()
        if row['state'] == 'done': break
        time.sleep(.05)
    assert 'finished page 4' in row.get('answer',''), row
    assert not app.state.store.all('SELECT run FROM desk_pending')
"""
    for phase, expected in [('first',23),('second',0)]:
        result=subprocess.run([sys.executable,'-c',program,phase],cwd=root,env=env,timeout=30,
                              capture_output=True,text=True,errors='replace')
        assert result.returncode == expected, result.stderr


def test_failed_document_is_available_from_project_list(tmp_path, monkeypatch):
    import time
    from fastapi.testclient import TestClient
    from app import desk_pi
    from app.main import create_app
    from app.store import Store
    app=create_app(Store(tmp_path),run_worker=False)
    app.state.models.catalog=lambda:[{'id':'gpt-test','isDefault':True}]
    def model(root,owner,prompt,model,images,cancelled,effort,tools):
        draft=Path(root)/'sample.json'
        draft.write_text('{"type":"xlsx","title":"sample","rows":[["one","two"]]}')
        tools('make_document',{'file':draft.name},draft.parent)
        raise ValueError('review interrupted')
    monkeypatch.setattr(desk_pi,'run',model)
    base='/api/study-workspace/'
    key=str(uuid.uuid4())
    with TestClient(app,headers={'X-Notes-Client':'local'}) as client:
        assert client.post(base+'runs/'+key,json={'thread':'ws-test','question':'sample request'}).is_success
        for _ in range(200):
            rows=client.get(base+'projects/default/runs').json()
            if rows and rows[0]['state']=='failed': break
            time.sleep(.025)
        item,=rows
        assert item['question']=='sample request' and item['filename'].endswith('.xlsx')
        assert client.get(base+'runs/'+key+'/draft').content.startswith(b'PK')
        assert client.get(base+'projects/other/runs').json()==[]
