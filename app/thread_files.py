import base64
from pathlib import Path

def install(store):
 with store.connect(True) as c:
  if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desk_original_data'").fetchone():
   c.execute('DROP TRIGGER IF EXISTS originals_cleanup')
   if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desk_originals'").fetchone():
    c.execute('ALTER TABLE desk_originals RENAME TO desk_original_data')
   else:
    c.execute('CREATE TABLE desk_original_data(id INTEGER PRIMARY KEY,turn INTEGER NOT NULL,name TEXT NOT NULL,raw BLOB NOT NULL)')
  c.execute('CREATE INDEX IF NOT EXISTS originals_turn ON desk_original_data(turn)')
  c.execute('CREATE TABLE IF NOT EXISTS desk_original_links(turn INTEGER,file INTEGER,PRIMARY KEY(turn,file))')
  c.execute('CREATE INDEX IF NOT EXISTS original_link_file ON desk_original_links(file)')
  c.execute("""CREATE VIEW IF NOT EXISTS desk_originals AS
      SELECT id,turn,name,raw FROM desk_original_data WHERE turn>0 UNION ALL
      SELECT d.id,l.turn,d.name,d.raw FROM desk_original_links l JOIN desk_original_data d ON d.id=l.file""")
  c.execute("""CREATE TRIGGER IF NOT EXISTS original_insert INSTEAD OF INSERT ON desk_originals
      BEGIN INSERT INTO desk_original_data(id,turn,name,raw) VALUES(NEW.id,NEW.turn,NEW.name,NEW.raw); END""")
  c.execute("""CREATE TRIGGER IF NOT EXISTS originals_cleanup AFTER DELETE ON desk_turns BEGIN
      UPDATE desk_original_data SET turn=0 WHERE turn=OLD.rowid;
      DELETE FROM desk_original_links WHERE turn=OLD.rowid;
      DELETE FROM desk_original_data WHERE turn=0 AND NOT EXISTS(
          SELECT 1 FROM desk_original_links WHERE file=desk_original_data.id);
      END""")


def save(c,turn,files):
 for f in files:c.execute('INSERT INTO desk_originals(turn,name,raw) VALUES(?,?,?)',(turn,str(f['name'])[:200],base64.b64decode(f['data'],validate=True)))

def lookup(store,pid,tid,args):
 from .pi_learning import text,image
 from .desk_groups import attachments
 src=' FROM desk_originals f JOIN desk_turns t ON t.rowid=f.turn WHERE t.project=? AND t.thread=?';key=args.get('number');page=args.get('page',1)
 if key is None:return [text([dict(r) for r in store.all('SELECT f.id AS number,f.name'+src+' ORDER BY f.id DESC LIMIT 100',(pid,tid))])]
 if type(key)!=int or type(page)!=int or page<1:raise ValueError('파일 번호와 페이지를 확인하세요.')
 row=store.one('SELECT f.name,f.raw'+src+' AND f.id=?',(pid,tid,key))
 if not row:return [text('이 대화에 해당 첨부가 없어요.')]
 name,rowdata=row['name'],row['raw'];ext=Path(name).suffix.lower()
 if ext=='.pdf':
  import pymupdf
  with pymupdf.open(stream=rowdata,filetype='pdf') as doc:
   if page>len(doc):return [text(f'총 {len(doc)}쪽입니다.')]
   p=doc[page-1];scale=min(2,1500/max(p.rect.width,p.rect.height,1));return [text(f'{name} · {page}/{len(doc)}쪽\n'+p.get_text()[:12000]),image(p.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False).tobytes('png'))]
 docs,imgs=attachments([{'name':name,'data':base64.b64encode(rowdata).decode()}]);return [text(docs)]+([image(imgs[page-1])] if page<=len(imgs) else [])
