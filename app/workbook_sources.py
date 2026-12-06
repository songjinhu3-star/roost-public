import base64

def catalog(store, course_ids):
    return store.classroom_client.call('catalog',ids=course_ids) if course_ids else {}

def read(store, course_ids, file_id, start, end):
    data, images = store.classroom_client.call('read',ids=course_ids,file=file_id,start=start,end=end)
    return data,[base64.b64decode(img) for img in images]

def label(entry, start, end):
    name = entry['name']
    if name.lower().endswith(('.pdf', '.txt', '.pptx', '.ppt')):
        name = name.rsplit('.', 1)[0]
    numbers = str(start) if start == end else f'{start}–{end}'
    return f"{name} {numbers}{entry['unit'] if entry['unit'] == '쪽' else '구간'}"

