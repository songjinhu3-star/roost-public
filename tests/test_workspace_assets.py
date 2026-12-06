import sqlite3,json
import pytest,pymupdf as z
from app.agent_figures import pack
from app.pi_learning import Tools
from app.workspace_assets import figure,output_pdf

class Store:
 def __init__(self):
  self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
  self.db.executescript('CREATE TABLE desk_turns(project,thread,answer);CREATE TABLE desk_originals(id,turn,name);CREATE TABLE desk_artifacts(id,turn,name,data);')
 def one(self,q,args):return self.db.execute(q,args).fetchone()
 def all(self,q,args):return self.db.execute(q,args).fetchall()

def test_scoped_assets_to_verified_multpage_output(tmp_path):
 s=Store();svg='<svg viewBox="0 0 480 320"><rect x="20" y="20" width="300" height="200" fill="green"/></svg>';s.db.execute('INSERT INTO desk_turns VALUES(?,?,?)',('p','a',pack('```svg\n'+svg+'\n```')));key='a'*32
 with z.open() as d:
  d.new_page();d.new_page().insert_text((20,40),'unchanged');raw=d.tobytes()
 s.db.execute('INSERT INTO desk_artifacts VALUES(?,?,?,?)',(key,1,'sample.pdf',raw));tools=Tools(s,'p','a',[],[],[],lambda _:None);listing=json.loads(tools('workspace_assets',{},tmp_path)[0]['text']);assert listing['figure_candidates']==[1] and listing['outputs'][0]['id']==key
 (tmp_path/'test.json').write_text(json.dumps({'type':'pdf_overlay','output_id':key,'notes':[{'page':1,'box':[.1,.2,.9,.7],'figure_turn':1}]}));tools('make_document',{'file':'test.json'},tmp_path);assert tools('preview_pdf',{'page':1},tmp_path)[1]['type']=='image'
 with z.open(stream=raw,filetype='pdf') as a,z.open(stream=tools.art[2],filetype='pdf') as b:
  assert len(b)==2 and a[0].get_pixmap().samples!=b[0].get_pixmap().samples and a[1].get_pixmap().samples==b[1].get_pixmap().samples
 for p,t in [('p','other'),('other','a')]:
  with pytest.raises(ValueError):figure(s,p,t,1)
  with pytest.raises(ValueError):output_pdf(s,p,t,key)
