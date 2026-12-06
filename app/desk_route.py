import re

def route(q,history,has_files):
    tiny=re.sub(r'[\s!.~?👋🙂]+','',q.casefold()); replies={'안녕':'안녕!','안녕하세요':'안녕하세요!','하이':'안녕!','hello':'Hello!','hi':'Hi!','고마워':'천만에요!','감사합니다':'천만에요!'}
    if not has_files and tiny in replies:return replies[tiny],False,False,q
    prior=next((str(t.get('text',''))[:300] for t in reversed(history) if isinstance(t,dict) and t.get('role')=='user'),'');query=(prior+' '+q) if prior and len(q)<32 and re.search(r'그럼|그러면|그거|거기|그 예|예외는|예시는',q) else q
    record=bool(re.search('오답|틀린|강점|약점|풀이 기록|복습 순서',query));explicit=bool(re.search('자료|교재|강의|스크립트|원문|출처|교수|주차|몇 쪽',query));return None,explicit or not (record or has_files),record,query
