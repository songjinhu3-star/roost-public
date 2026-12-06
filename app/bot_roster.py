"""Persist sidebar operations in the same transaction as section membership."""
import json

from fastapi import HTTPException


def install(app, store):
    with store.connect(True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS bot_roster_state(id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO bot_roster_state VALUES(1,'{}')")

    @app.get('/api/personal/bot-roster')
    def state():
        return json.loads(store.one("SELECT body FROM bot_roster_state WHERE id=1")['body'])

    @app.post('/api/personal/bot-roster')
    def update(body: dict):
        with store.connect(True) as db:
            state = json.loads(db.execute("SELECT body FROM bot_roster_state WHERE id=1").fetchone()[0])
            bots = {row[0]: row[1] or '' for row in db.execute("""
                SELECT a.id,json_extract(p.body,'$.section') FROM personal_apps a
                LEFT JOIN bot_appearance p ON p.id=a.id WHERE a.kind='bot' ORDER BY a.rowid""")}
            sections = list(dict.fromkeys([r[0] for r in db.execute("SELECT name FROM bot_sections ORDER BY rowid")]
                                          + [s for s in bots.values() if s]))
            action, source = body.get('type'), body.get('source')
            if not isinstance(source,str):
                raise ValueError('대상을 선택하세요.')
            if action in ('sectionReorder','renameSection','deleteSection'):
                if action == 'sectionReorder' and '' not in sections:
                    sections.append('')
                if not source and action != 'sectionReorder':
                    raise ValueError('미분류는 이름 변경이나 삭제를 할 수 없어요.')
                if source not in sections:
                    raise HTTPException(409,'섹션이 변경됐어요.')
                if action == 'sectionReorder':
                    target = body.get('target')
                    if target not in sections or target == source:
                        raise ValueError('다른 섹션을 선택하세요.')
                    sections.remove(source)
                    sections.insert(sections.index(target) + bool(body.get('after')), source)
                else:
                    name = ''
                    if action == 'renameSection':
                        name = body.get('name')
                        if not isinstance(name,str) or not 1 <= len(name.strip()) <= 60:
                            raise ValueError('섹션 이름을 확인하세요.')
                        name = name.strip()
                        if name in sections or name == '미분류':
                            raise ValueError('다른 섹션 이름을 입력하세요.')
                        sections[sections.index(source)] = name
                    else:
                        sections.remove(source)
                    db.execute("""UPDATE bot_appearance SET body=json_set(body,'$.section',?)
                                  WHERE json_extract(body,'$.section')=?""",(name,source))
                db.execute("DELETE FROM bot_sections")
                db.executemany("INSERT INTO bot_sections VALUES(?)",[(s,) for s in sections])
            else:
                if source not in bots and source != 'chief':
                    raise HTTPException(404,'봇을 찾을 수 없어요.')
                if action == 'move' and source in bots:
                    db.executemany("INSERT OR IGNORE INTO bot_sections VALUES(?)",[(s,) for s in sections])
                    target = body.get('target')
                    section = bots.get(target) if target else body.get('section','')
                    if target == source or section not in ['', *sections]:
                        raise ValueError('이동할 위치를 다시 선택하세요.')
                    order = list(dict.fromkeys([i for i in state.get('order',[]) if i in bots] + list(bots)))
                    order.remove(source)
                    index = order.index(target) + bool(body.get('after')) if target else len(order)
                    order.insert(index,source)
                    state['order'] = order
                    db.execute("""INSERT INTO bot_appearance VALUES(?,json_object('section',?))
                        ON CONFLICT(id) DO UPDATE SET body=json_set(body,'$.section',?)""",(source,section,section))
                    if target:
                        pins = set(state.get('pinned',[]))
                        (pins.add if target in pins else pins.discard)(source)
                        state['pinned'] = sorted(pins)
                elif action in ('pinned','hidden','unread') and type(body.get('value')) is bool:
                    values = set(state.get(action,[]))
                    (values.add if body['value'] else values.discard)(source)
                    state[action] = sorted(values)
                elif action == 'main':
                    state['main'] = source
                    state['hidden'] = [i for i in state.get('hidden',[]) if i != source]
                elif action == 'rename' and source in bots:
                    name = body.get('name')
                    if not isinstance(name,str) or not 1 <= len(name.strip()) <= 60:
                        raise ValueError('이름을 확인하세요.')
                    db.execute("UPDATE personal_apps SET name=? WHERE id=?",(name.strip(),source))
                    db.execute("UPDATE personal_bots SET name=? WHERE thread=?",(name.strip(),'bot-'+source))
                else:
                    raise ValueError('지원하지 않는 동작이에요.')
            db.execute("UPDATE bot_roster_state SET body=? WHERE id=1",(json.dumps(state),))
        return {'ok':True}

