import base64,re,xml.etree.ElementTree as ET
PROMPT='''시각화가 풀이 이해에 도움이 되면 네가 직접 그린 정적 벡터 그림 한 장을 답변 마지막 ```svg 블록에 넣는다. 외부 도구 호출 없음. SVG 루트는 viewBox="0 0 480 320". line polyline polygon path circle ellipse rect text g만 사용. 흰 배경, 16px 이상 레이블, 축·단위·필요한 점만 표시. 계산한 좌표와 절편·끝점·곡선 방향을 확인하고, 공간 도형은 보기 좋은 투영으로 그려라. 모르는 식이나 조건은 지어내지 않는다. 본문에도 그림의 핵심을 설명한다. 수학과 무관하면 그림 없음.'''
TAGS=set('svg line polyline polygon path circle ellipse rect text g'.split());ATTR=set('viewBox x y x1 x2 y1 y2 cx cy r rx ry width height points d fill stroke stroke-width stroke-dasharray stroke-linecap stroke-linejoin opacity fill-opacity stroke-opacity text-anchor font-size font-weight transform'.split())
def pack(answer):
 m=re.search(r'\s*```svg\s*\n(.*?)```\s*$',answer,re.S|re.I)
 if not m:return answer
 plain=answer[:m.start()].strip();xml=m[1].strip()
 try:
  if len(xml)>30000 or '<!' in xml or '<?' in xml:raise ValueError()
  root=ET.fromstring(xml);items=list(root.iter());ns='{http://www.w3.org/2000/svg}'
  if root.tag.removeprefix(ns)!='svg' or len(items)>350:raise ValueError()
  for n in items:
   n.tag=n.tag.removeprefix(ns)
   if n.tag not in TAGS:raise ValueError()
   for k,v in list(n.attrib.items()):
    if k not in ATTR or not re.fullmatch(r'[A-Za-z0-9_#.,+() %\-]+',v) or 'url' in v.lower():del n.attrib[k]
  root.set('xmlns',ns[1:-1]);root.set('viewBox',root.get('viewBox','0 0 480 320'));root.attrib.pop('width',None);root.attrib.pop('height',None)
  return plain+'\n\n[[study-figure:'+base64.b64encode(ET.tostring(root,encoding='utf-8')).decode()+']]'
 except (ValueError,ET.ParseError):return plain+'\n\n(그림을 표시하지 못했어요.)'
