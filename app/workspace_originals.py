"""Serve saved conversation attachments, never files from the host filesystem."""
import io
import re
import unicodedata
from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import Response
import pymupdf
from PIL import Image

PREFIX = '/api/study-workspace/originals/'
HEADERS = {'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff',
           'Content-Security-Policy':"sandbox; default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"}
# Intentionally select names, not blobs or trace. t is the authorized enclosing turn.
NAMES_SQL = '(SELECT json_group_array(name) FROM (SELECT f.name FROM desk_originals f WHERE f.turn=t.rowid ORDER BY f.id))'


def metadata(names):
    return [{'name': name, 'slot': slot} for slot, name in enumerate(names)]


def preview(name, raw):
    ext = name.rsplit('.', 1)[-1].lower()
    try:
        if ext == 'pdf' and raw.startswith(b'%PDF-') and raw.rstrip().endswith(b'%%EOF'):
            with pymupdf.open(stream=raw, filetype='pdf') as doc:
                if doc.is_pdf and not doc.is_repaired and not doc.needs_pass and doc.page_count:
                    return 'application/pdf'
        allowed = {'png': 'PNG', 'jpeg': 'JPEG', 'jpg': 'JPEG', 'webp': 'WEBP', 'gif':'GIF'}
        if ext in allowed:
            fmt = allowed[ext]
            with Image.open(io.BytesIO(raw), formats=[fmt]) as img:
                if img.width * img.height > 16_000_000 or getattr(img, 'is_animated', False):
                    return None
                img.verify()
            with Image.open(io.BytesIO(raw), formats=[fmt]) as img:
                img.load()
            return 'image/' + fmt.lower()
    except Exception:  # malformed/unsupported media remains downloadable, never inline
        pass
    return None


def routes(app, store):
    @app.get(PREFIX+'{turn}/{slot}')
    def original(turn:int, slot:int, project:str, thread:str):
        if not (0 < turn < 2**63 and 0 <= slot < 2**63):
            raise HTTPException(404)
        row = store.one('SELECT f.name,f.raw FROM desk_originals f JOIN desk_turns t ON t.rowid=f.turn '
                        'WHERE t.project=? AND t.thread=? AND t.rowid=? ORDER BY f.id LIMIT 1 OFFSET ?',
                        (project, thread, turn, slot))
        if not row:
            raise HTTPException(404)
        name = re.split(r'[/\\]', row['name'])[-1]
        name = ''.join(c if c.isalnum() or c in ' ._()-' else '_' for c in unicodedata.normalize('NFC', name)).strip(' .')[:200] or 'attachment'
        raw = row['raw']
        mime = preview(name, raw)
        mode = 'inline' if mime else 'attachment'
        disposition = f"{mode}; filename=\"attachment\"; filename*=UTF-8''{quote(name, safe='')}"
        return Response(raw, media_type=mime or 'application/octet-stream', headers={**HEADERS, 'Content-Disposition':disposition})
