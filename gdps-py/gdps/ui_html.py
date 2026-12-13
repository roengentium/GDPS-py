"""Single-page control panel (no external assets, works offline)."""

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GDPS-Py Control Panel</title>
<style>
:root{--bg:#14161a;--panel:#1d2026;--line:#2c313a;--fg:#e6e8eb;--dim:#8b93a1;--acc:#4ea1ff;--ok:#3ecf8e;--bad:#ff6b6b}
@media (prefers-color-scheme:light){:root{--bg:#f4f5f7;--panel:#fff;--line:#d8dce2;--fg:#1b1f24;--dim:#5b6472}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--fg)}
header{display:flex;align-items:center;gap:12px;padding:12px 20px;border-bottom:1px solid var(--line);background:var(--panel)}
h1{font-size:16px;margin:0;flex:1}
nav{display:flex;gap:4px;padding:8px 20px;border-bottom:1px solid var(--line);flex-wrap:wrap}
nav button{background:none;border:0;color:var(--dim);padding:6px 12px;border-radius:6px;cursor:pointer;font:inherit}
nav button.on{background:var(--acc);color:#fff}
main{padding:20px;max-width:1100px;margin:0 auto}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px;margin-bottom:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}
.stat b{display:block;font-size:24px}.stat span{color:var(--dim)}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}
th{color:var(--dim);font-weight:500}
input,select,button.btn{font:inherit;padding:6px 10px;border-radius:6px;border:1px solid var(--line);background:var(--bg);color:var(--fg)}
button.btn{background:var(--acc);border-color:var(--acc);color:#fff;cursor:pointer}
button.btn.ghost{background:none;color:var(--fg);border-color:var(--line)}button.btn.bad{background:var(--bad);border-color:var(--bad)}
button.sm{padding:2px 8px}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.pill{padding:2px 10px;border-radius:99px;font-size:12px;background:var(--line)}.pill.on{background:var(--ok);color:#06251a}
pre{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:10px;max-height:300px;overflow:auto;margin:0;white-space:pre-wrap}
.dim{color:var(--dim)}.err{color:var(--bad)}label{display:block;color:var(--dim);margin:8px 0 2px}
input[type=text],input[type=number],input[type=password]{width:100%;max-width:420px}
</style></head><body>
<header><h1>GDPS-Py Control Panel</h1><span id="pill" class="pill">...</span>
<button class="btn" id="toggle"></button></header>
<nav id="nav"></nav><main id="main"></main>
<script>
const TOKEN="__TOKEN__";
const $=(s)=>document.querySelector(s);
function h(tag,attrs,...kids){const e=document.createElement(tag);
  for(const[k,v]of Object.entries(attrs||{})){if(k==='on')for(const[ev,fn]of Object.entries(v))e.addEventListener(ev,fn);
    else if(k==='class')e.className=v;else if(v!==false&&v!=null)e.setAttribute(k,v===true?'':v)}
  for(const c of kids.flat())e.append(c==null?'':c);return e}
async function api(method,path,body,raw){
  const r=await fetch('/api/'+path,{method,headers:{'X-Admin-Token':TOKEN,...(raw?{}:{'Content-Type':'application/json'})},
    body:body===undefined?undefined:(raw?body:JSON.stringify(body))});
  if(raw)return r;
  const j=await r.json();if(!r.ok)throw new Error(j.error||r.statusText);return j}
function toast(el,msg,bad){el.textContent=msg;el.className=bad?'err':'dim'}
function table(cols,rows){return h('table',{},h('thead',{},h('tr',{},cols.map(c=>h('th',{},c)))),
  h('tbody',{},rows.map(r=>h('tr',{},r.map(c=>h('td',{},c))))))}
let state=null,tab='Dashboard',logN=0,timer=null;
const tabs={Dashboard,Accounts,Levels,Songs,Daily,Patcher,Settings};

async function refresh(){state=await api('GET','state');
  const p=$('#pill');p.textContent=state.running?'server running :'+state.port:'server stopped';p.className='pill'+(state.running?' on':'');
  const t=$('#toggle');t.textContent=state.running?'Stop server':'Start server';
  t.onclick=async()=>{try{await api('POST','server',{action:state.running?'stop':'start'});await refresh();render()}catch(e){alert(e.message)}}}
function nav(){const n=$('#nav');n.replaceChildren(...Object.keys(tabs).map(k=>h('button',{class:k===tab?'on':'',on:{click:()=>{tab=k;nav();render()}}},k)))}
async function render(){clearInterval(timer);const m=$('#main');m.replaceChildren();try{await tabs[tab](m)}catch(e){m.append(h('p',{class:'err'},e.message))}}

async function Dashboard(m){await refresh();const c=state.counts;
  m.append(h('div',{class:'grid card'},Object.entries(c).map(([k,v])=>h('div',{class:'stat'},h('b',{},v),h('span',{},k)))));
  m.append(h('div',{class:'card'},h('p',{},'Game server URL (put this in the patcher): ',h('b',{},state.config.public_url)),
    h('p',{class:'dim'},'Data folder: '+state.data_dir+'  -  copy this folder to move the whole server.'),
    h('div',{class:'row'},h('button',{class:'btn ghost',on:{click:async()=>{await api('POST','server',{action:'restart'});await refresh()}}},'Restart'))));
  const pre=h('pre',{},'');m.append(h('div',{class:'card'},h('b',{},'Live log'),pre));logN=0;
  const poll=async()=>{try{const L=await api('GET','logs?since='+logN);for(const[i,t,msg]of L){logN=i;pre.append(t+'  '+msg+'\n')}
    if(L.length)pre.scrollTop=pre.scrollHeight}catch(e){}};await poll();timer=setInterval(poll,1500)}

async function Accounts(m){const msg=h('span',{class:'dim'});const q=h('input',{type:'text',placeholder:'search username'});
  const box=h('div');const load=async()=>{const rows=await api('GET','accounts?q='+encodeURIComponent(q.value));
    box.replaceChildren(table(['ID','Username','Email','Stars','Role','Status',''],rows.map(a=>[a.id,a.username,a.email,a.stars??0,
      h('select',{on:{change:async e=>{await api('POST','accounts/'+a.id,{is_mod:+e.target.value})}}},[['0','user'],['1','mod'],['2','elder mod']].map(([v,t])=>h('option',{value:v,selected:+v===a.is_mod},t))),
      a.banned?'banned':'ok',h('span',{class:'row'},
        h('button',{class:'btn ghost sm',on:{click:async()=>{await api('POST','accounts/'+a.id,{banned:!a.banned});load()}}},a.banned?'Unban':'Ban'),
        h('button',{class:'btn ghost sm',on:{click:async()=>{const p=prompt('New password for '+a.username);if(p)try{await api('POST','accounts/'+a.id,{password:p});toast(msg,'password changed')}catch(e){toast(msg,e.message,1)}}}},'Set password'))])))};
  const f={u:h('input',{type:'text',placeholder:'username'}),p:h('input',{type:'password',placeholder:'password (6+)'}),e:h('input',{type:'text',placeholder:'email (optional)'})};
  m.append(h('div',{class:'card'},h('div',{class:'row'},f.u,f.p,f.e,h('button',{class:'btn',on:{click:async()=>{try{await api('POST','accounts',{username:f.u.value,password:f.p.value,email:f.e.value});toast(msg,'created');f.u.value=f.p.value='';load()}catch(e){toast(msg,e.message,1)}}}},'Create account')),msg),
    h('div',{class:'card'},h('div',{class:'row'},q,h('button',{class:'btn ghost',on:{click:load}},'Search')),box));load()}

async function Levels(m){const msg=h('span',{class:'dim'});const q=h('input',{type:'text',placeholder:'name, creator or level id'});const box=h('div');
  const load=async()=>{const rows=await api('GET','levels?q='+encodeURIComponent(q.value));
    box.replaceChildren(table(['ID','Name','Creator','Stars','Feat','Epic','DL','Likes','Rep',''],rows.map(l=>{
      const st=h('input',{type:'number',min:0,max:10,value:l.stars,style:'width:60px'});const fe=h('input',{type:'checkbox',checked:!!l.featured});const ep=h('input',{type:'checkbox',checked:!!l.epic});
      return[l.id,l.name,l.username,st,fe,ep,l.downloads,l.likes,l.reports,h('span',{class:'row'},
        h('button',{class:'btn sm',on:{click:async()=>{try{await api('POST','levels/'+l.id+'/rate',{stars:+st.value,featured:fe.checked,epic:ep.checked});toast(msg,'rated #'+l.id)}catch(e){toast(msg,e.message,1)}}}},'Rate'),
        h('button',{class:'btn bad sm',on:{click:async()=>{if(confirm('Delete level '+l.name+'?')){await api('POST','levels/'+l.id+'/delete',{});load()}}}},'Delete'))]})))};
  m.append(h('div',{class:'card'},h('div',{class:'row'},q,h('button',{class:'btn ghost',on:{click:load}},'Search'),msg),box));load()}

async function Songs(m){const msg=h('span',{class:'dim'});const box=h('div');
  const f={n:h('input',{type:'text',placeholder:'song name'}),a:h('input',{type:'text',placeholder:'artist'}),u:h('input',{type:'text',placeholder:'direct URL to an mp3/ogg'}),p:h('input',{type:'text',placeholder:'or: path to an audio file on this PC (it is copied + hosted by the server)'})};
  const load=async()=>{const rows=await api('GET','songs');box.replaceChildren(table(['Song ID','Name','Artist','Size MB','URL',''],rows.map(s=>[s.id,s.name,s.artist,s.size_mb,s.url,
    h('button',{class:'btn bad sm',on:{click:async()=>{await api('POST','songs/'+s.id+'/delete',{});load()}}},'Delete')])))};
  m.append(h('div',{class:'card'},h('p',{class:'dim'},'Custom songs are used in-game by their Song ID.'),f.n,f.a,f.u,f.p,h('div',{class:'row',style:'margin-top:8px'},
    h('button',{class:'btn',on:{click:async()=>{try{const r=await api('POST','songs',{name:f.n.value,artist:f.a.value||'Unknown',url:f.u.value,file_path:f.p.value});toast(msg,'added song id '+r.id);Object.values(f).forEach(i=>i.value='');load()}catch(e){toast(msg,e.message,1)}}}},'Add song'),msg)),
    h('div',{class:'card'},box));load()}

async function Daily(m){const msg=h('span',{class:'dim'});const box=h('div');const id=h('input',{type:'number',placeholder:'level id'});
  const ty=h('select',{},h('option',{value:0},'Daily'),h('option',{value:1},'Weekly demon'));
  const load=async()=>{const rows=await api('GET','daily');box.replaceChildren(table(['#','Type','Level','Starts'],rows.map(d=>[d.id,d.type?'weekly':'daily',d.level_id+' '+(d.name||'(deleted)'),new Date(d.start_ts*1000).toLocaleString()])))};
  m.append(h('div',{class:'card'},h('div',{class:'row'},id,ty,h('button',{class:'btn',on:{click:async()=>{try{await api('POST','daily',{level_id:+id.value,type:+ty.value});toast(msg,'queued');load()}catch(e){toast(msg,e.message,1)}}}},'Queue level'),msg),
    h('p',{class:'dim'},'Levels are queued one after another: each daily lasts 24h, each weekly 7 days.')),h('div',{class:'card'},box));load()}

async function Patcher(m){await refresh();const out=h('pre',{style:'display:none'});const msg=h('span',{class:'dim'});
  const url=h('input',{type:'text',value:state.config.public_url});const path=h('input',{type:'text',placeholder:'path on this PC, e.g. C:\\Games\\GeometryDash\\GeometryDash.exe'});
  const pkg=h('input',{type:'text',placeholder:'optional new Android package, same length as com.robtopx.geometryjump'});const file=h('input',{type:'file'});
  m.append(h('div',{class:'card'},h('p',{},'Rewrites the boomlings.com server URL inside GeometryDash.exe / an Android .apk / an iOS .ipa. The original file is never modified.'),
    h('label',{},'Your server URL (max 33 chars incl. http://; shorter URLs are padded automatically)'),url,
    h('label',{},'Option A - file on this computer'),path,
    h('div',{class:'row',style:'margin-top:8px'},h('button',{class:'btn',on:{click:async()=>{try{const r=await api('POST','patch',{path:path.value,url:url.value,package:pkg.value});out.style.display='block';out.textContent='Wrote '+r.output+'\n'+r.report;toast(msg,'done')}catch(e){toast(msg,e.message,1)}}}},'Patch file')),
    h('label',{},'Option B - pick a file (download the patched copy)'),file,
    h('div',{class:'row',style:'margin-top:8px'},h('button',{class:'btn ghost',on:{click:async()=>{if(!file.files[0])return toast(msg,'choose a file first',1);
      const f=file.files[0];const r=await api('POST','patch/upload?name='+encodeURIComponent(f.name)+'&url='+encodeURIComponent(url.value)+'&package='+encodeURIComponent(pkg.value),f,true);
      if(!r.ok){const j=await r.json();return toast(msg,j.error,1)}
      const b=await r.blob();const a=h('a',{href:URL.createObjectURL(b),download:(r.headers.get('Content-Disposition').match(/filename="(.+)"/)||[])[1]||'patched'});document.body.append(a);a.click();a.remove();
      out.style.display='block';out.textContent=decodeURIComponent(r.headers.get('X-Patch-Report'));toast(msg,'downloaded')}}},'Patch and download')),
    h('label',{},'Android only'),pkg,msg,out));
  m.append(h('div',{class:'card dim'},'Android/iOS packages must be re-signed after patching (see README). The patched Windows .exe works as-is.'))}

async function Settings(m){await refresh();const c=state.config;const msg=h('span',{class:'dim'});const F={};
  const field=(k,label,type='text')=>{F[k]=h('input',{type,value:c[k]});return[h('label',{},label),F[k]]};
  F.open_registration=h('input',{type:'checkbox',checked:!!c.open_registration});
  m.append(h('div',{class:'card'},field('server_name','Server name'),field('public_url','Public URL players use (also used by the patcher + song hosting)'),
    field('host','Listen address (127.0.0.1 = this PC only, 0.0.0.0 = LAN/internet)'),field('port','Game server port','number'),field('admin_port','Control panel port (restart app to apply)','number'),
    h('label',{},h('span',{},'Open registration '),F.open_registration),h('div',{class:'row',style:'margin-top:10px'},h('button',{class:'btn',on:{click:async()=>{
      const b={};for(const k of Object.keys(F))b[k]=F[k].type==='checkbox'?F[k].checked:F[k].value;
      try{await api('POST','config',b);toast(msg,'saved - restart the game server to apply host/port changes')}catch(e){toast(msg,e.message,1)}}}},'Save'),msg)))}

nav();refresh().then(render);setInterval(()=>{if(tab!=='Dashboard')refresh().catch(()=>{})},5000);
</script></body></html>
"""
