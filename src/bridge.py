"""Private newline-framed RPC on the app's pipes; no listening socket."""
import json, os, sys, threading
from concurrent.futures import ThreadPoolExecutor
os.umask(0o077)
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gallery

output=threading.Lock()
def respond(n,req):
    try:
        value=gallery.handle(req)
    except ValueError as e:
        value={'failure':str(e)[:95]}
    except PermissionError:
        value={'failure':'请允许访问下载目录，再重试'}
    except Exception:
        value={'failure':'读取失败，请检查知音楼是否已登录后刷新'}
    with output:
        print(json.dumps([n,value],ensure_ascii=False),flush=True)

if __name__=='__main__':
    with ThreadPoolExecutor(1) as index,ThreadPoolExecutor(4) as photos:
        for line in sys.stdin:
            n,req=json.loads(line)
            pool=index if req.get('action') in ('current','list') else photos
            pool.submit(respond,n,req)
