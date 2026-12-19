#!/usr/bin/env python3
import sys,struct,json
from pathlib import Path
OUT=Path.home()/'.local/share/nexus-spider/active_page.json'
def read_msg():
    raw=sys.stdin.buffer.read(4)
    if len(raw)!=4:return None
    n=struct.unpack('<I',raw)[0]
    if n>2_000_000:return None
    data=sys.stdin.buffer.read(n)
    if len(data)!=n:return None
    return json.loads(data.decode('utf-8'))
def write_msg(obj):
    b=json.dumps(obj).encode('utf-8'); sys.stdout.buffer.write(struct.pack('<I',len(b))+b); sys.stdout.buffer.flush()
def main():
    OUT.parent.mkdir(parents=True,exist_ok=True)
    while True:
        msg=read_msg()
        if msg is None:break
        if msg.get('type')=='page':
            tmp=OUT.with_suffix('.tmp'); tmp.write_text(json.dumps(msg,ensure_ascii=False),encoding='utf-8'); tmp.replace(OUT)
            write_msg({'ok':True})
if __name__=='__main__':main()
