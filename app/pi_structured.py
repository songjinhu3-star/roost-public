"""Subscription models and structured replies through the shared agent runtime."""
import json,re,tempfile,time,threading
from pathlib import Path
ACCOUNT='pi-local-chatgpt'
_cache=(0,[]);_lock=threading.Lock()
def ready():
 from .desk_providers import credential_status
 return credential_status('openai-codex') == 'ready'
def catalog():
 global _cache
 if not ready():return []
 with _lock:
  if time.monotonic()-_cache[0]<180 and _cache[1]:return _cache[1]
  from .desk_providers import pi_probe
  r=pi_probe('--no-extensions','--no-skills','--no-mcp','--list-models','gpt');ids=[]
  for line in r.stdout.decode('utf8','replace').splitlines():
   m=re.match(r'^openai-codex\s+(gpt-[\w.-]+)\s+',line.strip());
   if m:ids.append(m[1])
  # Pi's static catalog may list historical API-only models. Limit to models also offered to Codex subscribers.
  from .ai_chat import cli_models
  live=[m for m in cli_models() if m['id'] in ids];
  if not live:raise ValueError('Pi 구독 모델 목록을 확인할 수 없습니다.')
  _cache=(time.monotonic(),live);return live
