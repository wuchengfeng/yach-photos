"""On-demand Yach photo batches. Keep origin URLs and credentials out of the UI."""
import hashlib, os, re, subprocess, tempfile, threading, time
from pathlib import Path
import reader, photos

destination = Path.home()/'Downloads'/'知音楼图片'
catalog = {}
guard = threading.Lock()
slots = threading.BoundedSemaphore(4)

def clean(value):
    return re.sub(r'[/\\:\x00-\x1f]', '_', value).strip(' .')[:36] or '未知'

def batches(rows, labels, sid=None):
    groups, active = [], {}
    for m in rows:
        room = m['sessionId']
        if not room.startswith(('team-','p2p-')) or (sid and room!=sid):
            continue
        prev = active.get(room)
        if prev and (prev['sender'] != m['from'] or m['time']-prev['last'] > 120000):
            prev = None
        if not photos.imageurl(m):
            if prev and m.get('text','').strip():
                prev['caption'] = m['text'].strip()[:120]
            active.pop(room,None)
            continue
        if not prev:
            prev = dict(room=labels.get(room) or room, sid=room, sender=m['from'],
                        name=m.get('fromNick') or '未知', at=m['at'], caption='', items=[])
            active[room] = prev
            groups.append(prev)
        prev['items'].append(m)
        prev['last'] = m['time']
    return sorted(groups,key=lambda g:g['last'],reverse=True)

# Only UI events count: background receipts and delayed NIM events may concern
# another conversation. The blur event still names the room under the pin.
event_prefix=re.compile(r'^\d{4}-\d\d-\d\d \d\d-\d\d-\d\d:\d+ \[qyl\] "yach-im" ')
session_event=re.compile(r'^"yach/lib/session/index\.js" "setCurrentSession:isFocus:isfoced" "((?:team|p2p)-[0-9A-Za-z_-]+)"')
focus_event=re.compile(r'^(?:"electron-change\.js" "\+{4}focus\+{3}" (?:true|false) (?:true|false)|"yach-toggle-session-msg\.js" "切换会话->step3->activeRow") "([^"]*)" "([^"]*)"')

def current_room(account):
    if not account.isdigit():return ''
    try:
        logs=(reader.src/'yach-log/online').glob(account+'-mac-renderer-*.log')
        latest=max(logs,key=lambda f:f.stat().st_mtime_ns,default=None)
        if not latest:return ''
        with latest.open('rb') as stream:
            # Usually the event is within the last few KB. Stop at this launch.
            end=stream.seek(0,2)
            tail=b''
            while end:
                start=max(0,end-65536)
                stream.seek(start)
                lines=(stream.read(end-start)+tail).split(b'\n')
                tail=lines.pop(0) if start else b''
                for raw in reversed(lines):
                    if b'[qyl] "yach-im"' not in raw[:60]:continue
                    line=raw[:420].decode('utf-8','ignore')
                    prefix=event_prefix.match(line)
                    if not prefix:continue
                    event=line[prefix.end():]
                    match=session_event.match(event)
                    if match:return match[1]
                    match=focus_event.match(event)
                    if match:
                        uid,kind=match.groups()
                        if kind in ('team','p2p') and re.fullmatch('[0-9A-Za-z_-]+',uid):
                            return kind+'-'+uid
                        return ''
                end=start
    except OSError:pass
    return ''

def listing(days,active=False):
    account=reader.account_now()
    sid=current_room(account) if active else None
    if active and not sid:return dict(groups=[],reason='请打开知音楼聊天，再点当前会话。')
    rows,labels=reader.messages(account)
    minimum=int(time.time()*1000)-min(30,max(1,int(days)))*86400000
    groups=batches((m for m in rows if m['time']>=minimum),labels,sid)
    index={}
    for g in groups:
        first=g['items'][0]['key']
        batch=hashlib.sha256((account+first).encode()).hexdigest()[:10]
        folder=' · '.join((g['at'].replace(':','-'),clean(g['room']),clean(g['name']),batch))
        items=[]
        for i,m in enumerate(g['items'],1):
            key=hashlib.sha256((account+m['key']).encode()).hexdigest()[:32]
            items.append(dict(id=key,at=m['at'][11:]))
            index[key]=(account,m,folder,i)
        g['items']=items
    with guard:
        catalog.update(index)
        while len(catalog)>20000:catalog.pop(next(iter(catalog)))
    if active:return dict(groups=groups,sid=sid,name=labels.get(sid) or sid)
    return groups

def export(pic,folder,i):
    src=photos.cache/pic
    raw=src.read_bytes()
    ext=next((e for magic,e in [(b'\xff\xd8\xff','jpg'),(b'\x89PNG','png'),(b'GIF8','gif'),(b'RIFF','webp')] if raw.startswith(magic)),None)
    if raw[4:12] in (b'ftypheic',b'ftypheix',b'ftypmif1'):ext='heic'
    if not ext:raise ValueError('原图格式暂不支持')
    directory=destination/folder
    directory.mkdir(parents=True,exist_ok=True)
    if directory.is_symlink():raise ValueError('保存目录异常')
    name=directory/f'{i:03d}.{ext}'
    with tempfile.NamedTemporaryFile(dir=directory) as tmp:
        tmp.write(raw)
        tmp.flush()
        try:os.link(tmp.name,name)
        except FileExistsError:
            if name.is_symlink() or name.read_bytes()!=raw:raise ValueError('同名文件内容不同，未覆盖')
            return True
    return False

def lookup(key):
    with guard:entry=catalog.get(key)
    if not entry:raise ValueError('请刷新图片列表')
    account,m,folder,i=entry
    if account!=reader.account_now():raise ValueError('账号已切换，请刷新')
    return entry

def handle(x):
    action=x.get('action')
    if action=='current':return listing(x.get('days',30),active=True)
    if action=='list':return listing(x.get('days',1))
    account,m,folder,i=lookup(x.get('id'))
    if action=='show':
        path=destination/folder
        if not path.is_dir():raise ValueError('未找到保存目录')
        subprocess.Popen(['/usr/bin/open',str(path)])
        return True
    if action not in ('preview','save'):raise ValueError('未知图片操作')
    with slots:
        pic=photos.fetch(m)
        if not pic:raise ValueError('原图不可用，请重试')
        if action=='preview':return photos.preview(pic)
        return dict(folder=folder,existing=export(pic,folder,i))
