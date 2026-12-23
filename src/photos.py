"""Original transport and display-only previews. No fallback to a thumbnail."""
import base64, hashlib, http.client, os, re, subprocess, tempfile, threading
from pathlib import Path
from urllib.parse import urlsplit,unquote
import reader

tmp=tempfile.TemporaryDirectory(prefix='yach-photos-')
cache=Path(tmp.name)
locks=[threading.Lock() for _ in range(16)]
LIMIT=64*1024**2

def fields(m):
    payload=reader.parse(m.get('content'))
    data=payload.get('data')
    return data if isinstance(data,dict) and str(payload.get('type'))=='8' else {}

def imageurl(m):
    return fields(m).get('fileOriginUrl') or ''

def validate(m,raw):
    meta=fields(m)
    url=imageurl(m)
    if not url or url==meta.get('fileThumbnailUrl') or re.search(
        r'thumbnail|imagemogr|imageview|x-oss-process|/thumb/|[?&](resize|quality|width|height)=',unquote(url),re.I):
        raise ValueError('无法确认原图，已跳过')
    size=meta.get('fileSize')
    if str(size).isdigit() and int(size)>0 and len(raw)!=int(size):
        raise ValueError('原图大小不符，已跳过')

def fetch(m):
    url=imageurl(m)
    u=urlsplit(url)
    if u.scheme!='https' or u.hostname!='yach-static.zhiyinlou.com':return None
    key=hashlib.sha256(url.encode()).hexdigest()
    path=cache/key
    with locks[int(key[0],16)]:
        if not path.exists():
            c=http.client.HTTPSConnection(u.hostname,timeout=18)
            try:
                c.request('GET',u.path+('?'+u.query if u.query else ''))
                response=c.getresponse()
                if response.status!=200:return None
                raw=response.read(LIMIT+1)
            finally:c.close()
            if len(raw)>LIMIT:raise ValueError('超过 64 MB，未保存')
            validate(m,raw)
            stage=path.with_suffix('.part')
            stage.write_bytes(raw)
            os.replace(stage,path)
        else:validate(m,path.read_bytes())
    return key

def preview(pic):
    small=cache/('preview-'+pic+'.jpg')
    if not small.exists():
        stage=cache/(str(threading.get_ident())+'-'+pic+'.jpg')
        subprocess.run(['/usr/bin/sips','-Z','440','-s','format','jpeg',str(cache/pic),'--out',str(stage)],capture_output=True,timeout=15,check=True)
        stage.replace(small)
    return 'data:image/jpeg;base64,'+base64.b64encode(small.read_bytes()).decode()
