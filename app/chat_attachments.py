"""Course-scoped chat attachments, parsed locally without executing uploaded files."""
import io
import json
import shutil
import time
import zipfile
from pathlib import Path

import fitz
from PIL import Image,ImageOps
from fastapi import File,UploadFile,HTTPException
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from .store import uid

MAX_BYTES=20*1024*1024
MAX_FILES=5
MAX_IMAGES=20
ALLOWED={'.png','.jpg','.jpeg','.webp','.gif','.pdf','.txt','.md','.csv','.py','.json','.docx','.pptx'}

def check_archive(path):
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)>3000 or sum(i.file_size for i in infos)>100*1024*1024:raise ValueError('압축된 문서가 너무 큽니다. PDF나 텍스트로 저장해 첨부해 주세요.')

def parse(path,name):
    ext=Path(name).suffix.lower();text='';images=[];notice='';kind='document'
    if ext in {'.png','.jpg','.jpeg','.webp','.gif'}:
        kind='image'
        with Image.open(path) as im:
            if im.width*im.height>40_000_000:raise ValueError('이미지가 너무 큽니다. 가로·세로 크기를 줄여 주세요.')
            if getattr(im,'n_frames',1)>1:notice='움직이는 이미지는 첫 장을 읽습니다.'
            im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((2200,2200))
            out=io.BytesIO();im.save(out,format='PNG');images=[out.getvalue()]
    elif ext=='.pdf':
        with fitz.open(path) as doc:
            if doc.needs_pass:raise ValueError('암호를 해제한 PDF를 첨부해 주세요.')
            if not 1<=len(doc)<=12:raise ValueError('대화 첨부 PDF는 1~12쪽을 지원합니다. 필요한 쪽만 나누거나 과목 강의자료에 올려 주세요.')
            for page in doc:
                text+=f'\n[{page.number+1}쪽]\n'+page.get_text()[:12000]
                scale=min(1.7,1600/max(page.rect.width,page.rect.height))
                images.append(page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).tobytes('png'))
            notice=f'PDF {len(doc)}쪽의 이미지와 텍스트를 함께 읽습니다.'
    elif ext=='.docx':
        check_archive(path)
        from docx import Document
        doc=Document(path)
        text='\n'.join(p.text for p in doc.paragraphs)+'\n'+'\n'.join(' | '.join(c.text for c in row.cells) for table in doc.tables for row in table.rows)
        notice='문서의 텍스트와 표를 읽습니다. 그림·수식은 PDF나 사진으로 첨부해 주세요.'
    elif ext=='.pptx':
        check_archive(path)
        from pptx import Presentation
        deck=Presentation(path)
        text='\n'.join(f'[{i+1}쪽]\n'+'\n'.join(shape.text if shape.has_text_frame else '\n'.join(' | '.join(c.text for c in row.cells) for row in shape.table.rows) if shape.has_table else '' for shape in slide.shapes) for i,slide in enumerate(deck.slides))
        notice='슬라이드의 텍스트와 표를 읽습니다. 그림·수식은 PDF나 사진으로 첨부해 주세요.'
    else:
        raw=path.read_bytes()
        for encoding in ('utf-8-sig','utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'cp949'):
            try:text=raw.decode(encoding);break
            except UnicodeError:continue
        if not text or '\x00' in text:raise ValueError('텍스트 인코딩을 읽을 수 없습니다. UTF-8 텍스트로 저장해 주세요.')
    if not text.strip() and not images:raise ValueError('읽을 수 있는 텍스트가 없습니다. PDF 또는 사진으로 첨부해 주세요.')
    if len(text)>60000:notice+=' 긴 문서는 앞 60,000자에서 먼저 발췌하며, 필요하면 원본을 추가로 읽습니다.'
    return kind,text[:60000],images,notice.strip()
