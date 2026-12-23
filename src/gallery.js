const $=id=>document.getElementById(id)
let groups=[],current,selected=new Set(),saving=false,version=0,anchor,shown
async function request(action,id){
 const v=await window.webkit.messageHandlers.photos.postMessage({action,id,days:$('days').value})
 if(v.failure)throw Error(v.failure)
 return v
}
async function pool(items,fn){
 let n=0
 async function worker(){while(n<items.length)await fn(items[n++])}
 await Promise.all(Array.from({length:4},worker))
}
function update(){

 $('save').disabled=saving||!selected.size
 $('save').textContent=saving?'保存中…':'保存 '+selected.size+' 张原图'
 $('all').disabled=saving||!current
 $('all').textContent=current&&selected.size===current.items.length?'取消全选':'全选'
 for(const b of $('grid').children){
  const on=selected.has(b.dataset.id)
  b.setAttribute('aria-pressed',on)
  b.querySelector('i').textContent=on?'✓':''
 }
}
function choose(group){
 if(saving)return
 const token=++version
 current=group;anchor=null
 selected=new Set(group?.items.map(m=>m.id))
 $('show').hidden=true
 $('title').textContent=group?group.name+' · '+group.room:'没有匹配的图片'
 $('caption').textContent=group?[group.at,group.items.length+' 张',group.caption].filter(Boolean).join('  ·  '):'可换关键词或扩大时间范围。仅显示本机已有记录。'
 $('status').textContent='保存至「下载 / 知音楼图片」 · 原文件不压缩'
 const grid=$('grid')
 grid.replaceChildren();grid.scrollTop=0
 for(const b of $('groups').children)b.setAttribute('aria-current',b.dataset.id===group?.items[0].id)
 const items=group?.items||[]
 items.forEach((m,index)=>{
  const b=document.createElement('button')
  b.dataset.id=m.id
  b.innerHTML='<div class="preview">读取中…</div><i></i><small><span></span><span></span></small>'
  b.querySelector('span').textContent=String(index+1).padStart(2,'0')+' · '+m.at
  b.onclick=e=>{
   if(saving)return
   const from=e.shiftKey&&anchor!==null?anchor:index,on=!selected.has(m.id)
   for(let j=Math.min(from,index);j<=Math.max(from,index);j++)on?selected.add(items[j].id):selected.delete(items[j].id)
   anchor=index;update()
  }
  grid.append(b)
 })
 update()
 pool([...grid.children],async b=>{
  if(token!==version)return
  try{
   const pic=await request('preview',b.dataset.id)
   if(token!==version)return
   const img=new Image();img.alt='预览不可用';img.loading='lazy';img.src=pic
   b.firstChild.replaceWith(img)
  }catch{b.firstChild.textContent='预览失败 · 保存时重试'}
 })
}
let scoped=true,roomName='',reason='',reopen=false
function filter(){
 const words=$('q').value.toLowerCase().trim().split(/\s+/)
 const matches=groups.filter(g=>words.every(w=>[g.room,g.sid,g.name,g.caption,g.at].join(' ').toLowerCase().includes(w)))
 $('count').textContent=(scoped?(roomName||'当前会话'):'全部会话')+' · '+matches.length+' 组'
 const list=$('groups')
 list.replaceChildren()
 for(const g of matches){
  const b=document.createElement('button')
  b.dataset.id=g.items[0].id
  b.innerHTML='<span><em></em><strong></strong></span><span></span><small></small>'
  b.querySelector('em').textContent=g.items.length+' 张'
  b.querySelector('strong').textContent=g.name
  b.children[1].textContent=g.caption||g.room
  b.lastChild.textContent=g.at.slice(5,16)+' · '+g.room
  b.lastChild.style.cssText='white-space:nowrap;overflow:hidden;text-overflow:ellipsis'
  b.onclick=()=>choose(g)
  list.append(b)
 }
 choose(matches[0])
 if(!matches.length&&!$('q').value.trim()){
  $('title').textContent=reason?'未显示其他会话的图片':'该时段暂无图片'
  $('caption').textContent=reason||'可扩大时间范围，或在知音楼消息同步后刷新。'
 }
}
// Called by the native floating panel on every invocation, including reuse.
function reloadGallery(){
 if(saving)return
 if($('reload').disabled){reopen=true;return}
 $('days').value='30'
 return switchScope(true)
}
function switchScope(active){
 scoped=active
 $('scope').setAttribute('aria-pressed',String(active))
 $('every').setAttribute('aria-pressed',String(!active))
 $('q').value=''
 return refreshGroups()
}
async function refreshGroups(){
 if(saving||$('reload').disabled)return
 clearTimeout(debounce)
 groups=[];roomName='';reason=''
 $('groups').replaceChildren()
 choose(null)
 $('title').textContent=scoped?'正在定位当前会话…':'正在整理图片…'
 $('count').textContent='读取本机记录…'
 $('caption').textContent='首次读取可能需要十几秒，请保持知音楼已登录。'
 for(const id of ['scope','every','reload','days'])$(id).disabled=true
 try{
  const v=await request(scoped?'current':'list')
  groups=scoped?v.groups:v
  if(scoped){roomName=v.name||'';reason=v.reason||''}
  if(!reopen)filter()
 }catch(e){$('count').textContent='读取失败';$('title').textContent='请刷新重试';$('status').textContent=e.message}
 finally{
  for(const id of ['scope','every','reload','days'])$(id).disabled=false
  if(reopen){reopen=false;reloadGallery()}
  else update()
 }
}
$('scope').onclick=()=>switchScope(true)
$('every').onclick=()=>switchScope(false)
$('reload').onclick=refreshGroups
$('days').onchange=refreshGroups
let debounce
$('q').oninput=()=>{clearTimeout(debounce);debounce=setTimeout(filter,180)}
$('all').onclick=()=>{selected=selected.size===current.items.length?new Set():new Set(current.items.map(m=>m.id));update()}
$('show').onclick=()=>request('show',shown).catch(e=>$('status').textContent=e.message)
$('save').onclick=async()=>{
 if($('reload').disabled)return
 clearTimeout(debounce)
 const targets=[...$('grid').children].filter(b=>selected.has(b.dataset.id))
 const bar=$('bar'),failed=new Set()
 let existing=0
 saving=true;shown=null;update()
 $('show').hidden=true
 bar.hidden=false;bar.max=targets.length;bar.value=0
 for(const id of ['days','q','reload','scope','every'])$(id).disabled=true
 try{
  await pool(targets,async b=>{
   const id=b.dataset.id,label=b.querySelector('span:last-child')
   try{
    const r=await request('save',id)
    shown=id
    if(r.existing)existing++
    label.textContent=r.existing?'已存在':'已保存'
   }catch(e){failed.add(id);label.textContent='失败';label.title=e.message}
   $('status').textContent='正在保存 '+(++bar.value)+' / '+targets.length
  })
  $('status').textContent='新增 '+(targets.length-failed.size-existing)+' 张 · 已存在 '+existing+' 张'+(failed.size?' · '+failed.size+' 张失败，已选中可重试':'')
  $('show').hidden=!shown
  if(failed.size)selected=failed
 }finally{
  saving=false;bar.hidden=true
  for(const id of ['days','q','reload','scope','every'])$(id).disabled=false
  update()
 }
}
reloadGallery()
