"""Retrieve lecture and transcript evidence independently of question scope."""
import json
import re
import math
from collections import Counter,defaultdict
from .store import dumps

def pool(store,cid):
    return store.classroom_client.call('pool',cid=cid)


def grams(text):
    terms=[]
    for word in re.findall(r'[a-zA-Z0-9_]+|[가-힣]+',text.lower()):
        terms.append(word)
        if re.search('[가-힣]',word):terms.extend(word[i:i+2] for i in range(len(word)-1))
    return Counter(terms)

def retrieve(store,cid,queries,per_kind=4,max_chars=28000,rows=None):

    rows=pool(store,cid) if rows is None else rows
    ranked=[]
    for query in queries:
        query=re.sub(r'\[(?:요청|검증|객관식|단답식)[^\]]*\]',' ',query)
        query=re.sub(r'강의 원문|검증 보류|정답|빈칸|다음 중|해당하는|쓰시오|고르시오|무엇인가|올바른|옳은|설명으로',' ',query)
        terms=grams(query)
        for kind in ('material','script'):
            docs=[(r,grams(r['text'])) for r in rows if r['kind']==kind]
            df=Counter(t for _,counts in docs for t in counts);avg=sum(sum(c.values()) for _,c in docs)/max(1,len(docs));scored=[]
            for row,counts in docs:
                length=sum(counts.values());score=0
                for t in terms:
                    tf=counts[t]
                    if tf:score+=math.log(1+(len(docs)-df[t]+.5)/(df[t]+.5))*tf*2.2/(tf+1.2*(.25+.75*length/max(1,avg)))*min(2,terms[t])
                if score:scored.append((score,row))
            ranked.append([r for _,r in sorted(scored,key=lambda pair:pair[0],reverse=True)[:per_kind]])
    chosen=[];seen=set();budget=max_chars
    for i in range(per_kind):
        for group in ranked:
            if i>=len(group):continue
            r=group[i]
            if r['id'] in seen or budget<300:continue
            item={**r,'text':r['text'][:budget]};budget-=len(item['text']);chosen.append(item);seen.add(r['id'])
    return chosen
