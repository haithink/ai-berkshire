"""DeepSeek implementation, reviewed path and schema handling."""
import json,os,re,stat
from pathlib import Path
class Store:
 def __init__(self,root):self.root=os.path.abspath(os.fspath(root))
 def _bad(self):raise ValueError("invalid")
 def _safe(self,p):
  try:
   st=os.lstat(p)
   if stat.S_ISLNK(st.st_mode):self._bad()
   if hasattr(os.path,"isjunction") and os.path.isjunction(p):self._bad()
  except FileNotFoundError:pass
  except (OSError,ValueError):self._bad()
 def _check(self,id,target=False):
  if not isinstance(id,str) or not re.fullmatch(r"[0-9a-f]{24}",id):self._bad()
  p=Path(self.root)
  for parent in [*reversed(p.parents),p]:self._safe(str(parent))
  if target:self._safe(os.path.join(self.root,id+".json"));self._safe(os.path.join(self.root,id+".json.pending"))
  return os.path.join(self.root,id+".json")
 def path(self,id):return self._check(id,True)
 def _rec(self,x):
  if not isinstance(x,dict) or set(x)-{"id","created","status","code","strategy","result","error","params"}:self._bad()
  if not {"id","created","status","code","strategy"}<=set(x):self._bad()
  for k in ("id","created","status","code","strategy"):
   v=x[k]
   if k=="id":
    if not isinstance(v,str) or not re.fullmatch(r"[0-9a-f]{24}",v):self._bad()
   elif k=="created":
    if not isinstance(v,str) or len(v)>32:self._bad()
   elif not isinstance(v,str):self._bad()
  return x
 def write(self,record):
  r=self._rec(record);id=r["id"];p=self._check(id,True);d=os.path.join(self.root,id+".json.pending")
  try:data=json.dumps(r,ensure_ascii=False,allow_nan=False).encode()
  except (TypeError,ValueError):self._bad()
  if len(data)>16*1024*1024:raise ValueError('回测记录超过16MB，请减少运行范围或自定义记录。')
  try:
   if not os.path.isdir(self.root):os.makedirs(self.root,exist_ok=True)
  except OSError:self._bad()
  self._check(id,True)
  try:
   if os.path.exists(d):os.unlink(d)
   fd=os.open(d,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
   with os.fdopen(fd,"wb") as f:f.write(data)
   self._check(id,True);os.replace(d,p)
  except (OSError,ValueError):
   if os.path.isfile(d) and not os.path.islink(d):os.unlink(d)
   self._bad()
 def read(self,id):
  p=self._check(id,True)
  try:
   fd=os.open(p,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0))
   with os.fdopen(fd,"rb") as f:
    b=f.read(16*1024*1024+1)
  except (OSError,ValueError):self._bad()
  if len(b)>16*1024*1024:self._bad()
  try:r=json.loads(b.decode("utf-8"))
  except (ValueError,UnicodeError):self._bad()
  self._rec(r)
  if r["id"]!=id:self._bad()
  return r
 def history(self):
  if not os.path.isdir(self.root) or os.path.islink(self.root):return []
  if hasattr(os.path,"isjunction") and os.path.isjunction(self.root):return []
  out=[]
  try:names=os.listdir(self.root)
  except OSError:self._bad()
  for n in names:
   if not re.fullmatch(r"[0-9a-f]{24}\.json",n):continue
   try:r=self.read(n[:-5]);r.pop("result",None);out.append(r)
   except ValueError:continue
  out.sort(key=lambda x:x.get("created",""),reverse=True)
  return out[:30]
