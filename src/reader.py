"""Read snapshots of the signed-in Mac client's local message store."""
import datetime, json, struct, sys, types, tempfile, time, re, itertools
from pathlib import Path
home=Path.home()/'Library/Application Support'
folder=home/'知音楼/online/IndexedDB/file__0.indexeddb.leveldb'
src=home/'YachData'

def parse(v):
    try:
        x=json.loads(v)
        return x if isinstance(x,dict) else {}
    except (TypeError,ValueError):return {}

def dependencies():
    import cramjam
    for name,fn in [('snappy',cramjam.snappy.decompress_raw),('zstd',cramjam.zstd.decompress)]:
        if name not in sys.modules:
            m=types.ModuleType(name)
            m.decompress=lambda data,f=fn:bytes(f(data))
            sys.modules[name]=m
    from dfindexeddb.leveldb.record import LevelDBRecord
    from dfindexeddb.indexeddb.chromium.blink import V8ScriptValueDecoder
    return LevelDBRecord,V8ScriptValueDecoder

def signature():
    return {f:(f.stat().st_ino,f.stat().st_size,f.stat().st_mtime_ns) for pattern in ('*.ldb','*.log') for f in folder.glob(pattern) if f.stem.isdigit()}

def normalize(m,seq):
    sid=m.get('sessionId') or ''
    if not sid.startswith(('p2p-','team-')) or not m.get('idClient') or m.get('status') in ('fail','failed','sending','deleted'):return
    row={}
    for field in ('idClient','text','sessionId','from','time','target','to','type','scene','idServer','fromNick','content','custom','attach','file'):
        x=m.get(field)
        if x is None:x=''
        elif isinstance(x,(dict,list)):x=json.dumps(x,ensure_ascii=False,default=str)
        row[field]=str(x)
    row.update(time=int(m['time']),id=-seq,source='知音楼消息库')
    if not row['text'] and row['content']:
        data=parse(row['content']).get('data')
        if isinstance(data,dict):
            value=data.get('textMsg') or data.get('textMsgPc')
            if isinstance(value,str):row['text']=value
    row.update(key=sid+'/'+row['idClient'],at=datetime.datetime.fromtimestamp(row['time']/1000).strftime('%Y-%m-%d %H:%M:%S'))
    return {k:row[k] for k in ('sessionId','key','at','time','text','from','fromNick','content')}

def payload(raw,a):
    i=0
    while raw[i]&128:i+=1
    v=raw[i+1:]
    if v.startswith(b'\xff\x11\x01'):
        n=0;shift=0
        for c in v[3:]:
            n|=(c&127)<<shift
            if c<128:break
            shift+=7
        matches=[p for p in (folder.with_suffix('.blob')/format(a,'x')).glob('*/*') if p.stat().st_size==n]
        if len(matches)!=1:raise ValueError('外部消息正文待补')
        v=matches[0].read_bytes()
    return v

def parse_files(a,files,previous,meta,minimum):
    reader,decoder=dependencies()
    changed=[p for p in files if files[p]!=previous.get(p)]
    if not changed:return [],0
    def records():
        for p in changed:
            for it in reader.FromFile(p):yield it.record
    # Resolve the account and object store from live IndexedDB metadata, never by file order.
    if not previous:
        metadata={}
        for r in records():
            k=r.key
            if k[:5]==b'\0\0\0\0\xc9' or (len(k)==7 and k[0]==k[2]==k[3]==k[6]==0 and k[4]==50):
                if k not in metadata or metadata[k][0]<r.sequence_number:metadata[k]=(r.sequence_number,r.value)
        label=('nim-'+a).encode('utf-16-be')
        ids={int.from_bytes(v,'little') for k,(_,v) in metadata.items() if k[:5]==b'\0\0\0\0\xc9' and k.endswith(label) and v}
        if len(ids)!=1:raise ValueError('未定位当前账号消息库')
        num=ids.pop()
        stores=[k[5] for k,(_,v) in metadata.items() if k[:5]==bytes([0,num,0,0,50]) and v=='msg1'.encode('utf-16-be')]
        if len(stores)!=1:raise ValueError('消息表结构变化')
        meta.update(num=num,store=stores[0])
    prefix=bytes([0,meta['num'],meta['store'],1])
    newest={}
    for r in records():
        if not r.key.startswith(prefix):continue
        if r.key not in newest or r.sequence_number>newest[r.key][0]:newest[r.key]=(r.sequence_number,r.value)
    out=[];failed=0
    for seq,raw in newest.values():
        if not raw:continue
        try:
            v=payload(raw,meta['num'])
            offset=v.find(b'"\x04timeN')
            if offset>=0 and struct.unpack_from('<d',v,offset+7)[0]<minimum:continue
            m=decoder.FromBytes(v)
            if m['time']<minimum:continue
            row=normalize(m,seq)
            if row:out.append((seq,row))
        except Exception:failed+=1
    return out,failed

def names(account):
    out={}
    def walk(v):
        if isinstance(v,list):
            for x in v:walk(x)
        if isinstance(v,dict):
            if v.get('tid') and v.get('name'):out['team-'+str(v['tid'])]=v['name']
            for x in v.values():walk(x)
    try:walk(json.loads((src/'yach-storage/online/backup-storage.json').read_text())['searchRecord'][account])
    except Exception:pass
    return out

def account_now():
    files=(src/'yach-log/online').glob('*-mac-renderer-*.log')
    latest=max((p for p in files if p.name.split('-')[0].isdigit()),key=lambda p:p.stat().st_mtime_ns,default=None)
    if not latest:raise ValueError('请先打开知音楼并进入聊天')
    return latest.name.split('-')[0]

snapshot=None
def messages(account):
    global snapshot
    files=signature()
    if not files:raise ValueError('找不到本机聊天记录，请确认知音楼已登录')
    if not snapshot or snapshot[0]!=account or time.time()-snapshot[1]>600 or snapshot[2].keys()-files.keys():
        snapshot=(account,time.time(),{},{},{})
    _,start,previous,meta,records=snapshot
    if previous!=files:
        with tempfile.TemporaryDirectory() as folder_tmp:
            changed={}
            for path,sig in files.items():
                if sig==previous.get(path):continue
                if path.suffix=='.log':
                    target=Path(folder_tmp)/path.name
                    with path.open('rb') as f:target.write_bytes(f.read(sig[1]))
                    changed[target]=sig
                else:changed[path]=sig
            updates,failed=parse_files(account,changed,previous,meta,int((time.time()-31*86400)*1000))
        if account_now()!=account:raise ValueError('账号已切换，请刷新')
        for seq,row in updates:
            key=row['key']
            if key not in records or records[key][0]<seq:records[key]=(seq,row)
        snapshot=(account,start,files,meta,records)
    ordered=sorted(records.values(),key=lambda pair:(pair[1]['time'],pair[0]))
    labels=names(account)
    for _,m in ordered:
        if m['sessionId'].startswith('p2p-') and m['from']!=account and m['fromNick']:
            labels[m['sessionId']]=m['fromNick']
    return [row for _,row in ordered],labels
