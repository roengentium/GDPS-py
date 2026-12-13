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
const tabs={Dashboard,Accounts,Levels,Songs,Daily,Packs,Gauntlets,Lists,Quests,Patcher,Settings};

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
  // stars value -> label; also reverse lookup
  const DIFFS=[
    {stars:0,label:'Unrated'},
    {stars:1,label:'Auto (1★)'},
    {stars:2,label:'Easy (2★)'},
    {stars:3,label:'Normal (3★)'},
    {stars:4,label:'Hard (4★)'},
    {stars:5,label:'Hard (5★)'},
    {stars:6,label:'Harder (6★)'},
    {stars:7,label:'Harder (7★)'},
    {stars:8,label:'Insane (8★)'},
    {stars:9,label:'Insane (9★)'},
    {stars:10,label:'Demon (10★)'}
  ];
  const DEMONS=[{v:3,l:'Easy Demon'},{v:4,l:'Medium Demon'},{v:0,l:'Hard Demon'},{v:5,l:'Insane Demon'},{v:6,l:'Extreme Demon'}];
  function starsOf(l){return +l.stars||0}
  function demonOf(l){const v=+l.demon_diff; return (v===0||v)?v:0}
  async function applyRate(id,stars,featured,epic,demonDiff){
    const body={stars:+stars,featured:!!featured,epic:!!epic};
    if(+stars===10)body.demon_diff=(demonDiff===''||demonDiff==null)?0:+demonDiff;
    await api('POST','levels/'+id+'/rate',body);
  }
  const load=async()=>{const rows=await api('GET','levels?q='+encodeURIComponent(q.value));
    box.replaceChildren(table(['ID','Name','Creator','Difficulty','Demon','Feat','Epic','DL','Likes',''],rows.map(l=>{
      const diff=h('select',{style:'min-width:130px'},DIFFS.map(d=>h('option',{value:d.stars,selected:d.stars===starsOf(l)},d.label)));
      const dem=h('select',{style:'min-width:120px',disabled:starsOf(l)!==10},DEMONS.map(d=>h('option',{value:d.v,selected:d.v===demonOf(l)},d.l)));
      const fe=h('input',{type:'checkbox',checked:!!l.featured,title:'Featured'});
      const ep=h('input',{type:'checkbox',checked:!!l.epic,title:'Epic'});
      const save=async()=>{try{await applyRate(l.id,diff.value,fe.checked,ep.checked,dem.value);dem.disabled=+diff.value!==10;toast(msg,'rated #'+l.id+' → '+DIFFS.find(d=>d.stars==+diff.value).label+(+diff.value===10?' / '+DEMONS.find(d=>d.v==+dem.value).l:''))}catch(e){toast(msg,e.message,1)}};
      diff.onchange=()=>{dem.disabled=+diff.value!==10;save()};
      dem.onchange=save;fe.onchange=save;ep.onchange=save;
      return[l.id,l.name,l.username,diff,dem,fe,ep,l.downloads,l.likes,h('span',{class:'row'},
        h('button',{class:'btn bad sm',on:{click:async()=>{if(confirm('Delete level '+l.name+'?')){await api('POST','levels/'+l.id+'/delete',{});load()}}}},'Delete'))]})))};
  const file=h('input',{type:'file',accept:'.gmd,.gmd2,application/octet-stream'});
  const aid=h('input',{type:'number',placeholder:'account id (0 = guest importer)',value:'0',style:'width:180px'});
  const uname=h('input',{type:'text',placeholder:'guest username if account id is 0',value:'Imported'});
  m.append(
    h('div',{class:'card'},
      h('p',{class:'dim'},'Import a GDShare .gmd or .gmd2 level file. The level is added to the database and becomes downloadable in-game.'),
      h('div',{class:'row',style:'flex-wrap:wrap;gap:8px'},file,aid,uname,
        h('button',{class:'btn',on:{click:async()=>{
          if(!file.files[0])return toast(msg,'choose a .gmd / .gmd2 file first',1);
          const f=file.files[0];
          try{
            const r=await api('POST','levels/import?name='+encodeURIComponent(f.name)
              +'&account_id='+encodeURIComponent(aid.value||'0')
              +'&username='+encodeURIComponent(uname.value||'Imported'),f,true);
            const j=await r.json().catch(()=>({}));
            if(!r.ok)throw new Error(j.error||r.statusText);
            toast(msg,'imported #'+j.id+' "'+j.name+'"'+(j.objects?' ('+j.objects+' objects)':''));
            file.value='';load();
          }catch(e){toast(msg,e.message,1)}
        }}},'Import GMD'),msg)),
    h('div',{class:'card'},
      h('p',{class:'dim'},'Change difficulty, demon type, Featured or Epic — saves immediately on change. No Rate button needed.'),
      h('div',{class:'row'},q,h('button',{class:'btn ghost',on:{click:load}},'Search')),box));load()}

async function Songs(m){const msg=h('span',{class:'dim'});const box=h('div');
  const f={
    n:h('input',{type:'text',placeholder:'song name'}),
    a:h('input',{type:'text',placeholder:'artist'}),
    id:h('input',{type:'number',placeholder:'song id (optional – use Newgrounds id if the level expects it)',style:'max-width:420px'}),
    u:h('input',{type:'text',placeholder:'direct URL to an mp3/ogg (optional if you upload a file)'}),
    file:h('input',{type:'file',accept:'audio/*,.mp3,.ogg,.wav'})
  };
  const load=async()=>{const rows=await api('GET','songs');box.replaceChildren(table(['Song ID','Name','Artist','Size MB','URL',''],rows.map(s=>[s.id,s.name,s.artist,s.size_mb,s.url,
    h('button',{class:'btn bad sm',on:{click:async()=>{await api('POST','songs/'+s.id+'/delete',{});load()}}},'Delete')])))};
  async function doAdd(){
    try{
      let r;
      if(f.file.files[0]){
        const file=f.file.files[0];
        const qs=new URLSearchParams({
          name:f.n.value||file.name.replace(/\.[^.]+$/,''),
          artist:f.a.value||'Unknown',
          song_id:f.id.value||'',
          filename:file.name
        });
        const resp=await api('POST','songs/upload?'+qs.toString(),file,true);
        r=await resp.json().catch(()=>({}));
        if(!resp.ok)throw new Error(r.error||resp.statusText);
      }else{
        r=await api('POST','songs',{name:f.n.value,artist:f.a.value||'Unknown',url:f.u.value,song_id:f.id.value||null});
      }
      toast(msg,'added song id '+r.id+(r.url?' → '+r.url:''));
      Object.values(f).forEach(i=>{if(i.type==='file')i.value='';else i.value=''});
      load();
    }catch(e){toast(msg,e.message,1)}
  }
  m.append(
    h('div',{class:'card'},
      h('p',{class:'dim'},'Custom songs are used in-game by their Song ID. If a level was built with a Newgrounds song id, set that same id here so the game finds the track.'),
      h('label',{},'Name'),f.n,
      h('label',{},'Artist'),f.a,
      h('label',{},'Song ID (optional)'),f.id,
      h('label',{},'Upload audio file'),f.file,
      h('label',{},'…or paste a direct URL'),f.u,
      h('div',{class:'row',style:'margin-top:10px'},
        h('button',{class:'btn',on:{click:doAdd}},'Add song'),msg)),
    h('div',{class:'card'},box));load()}

async function Daily(m){const msg=h('span',{class:'dim'});const box=h('div');const id=h('input',{type:'number',placeholder:'level id'});
  const ty=h('select',{},h('option',{value:0},'Daily'),h('option',{value:1},'Weekly demon'));
  const load=async()=>{const rows=await api('GET','daily');box.replaceChildren(table(['#','Type','Level','Starts'],rows.map(d=>[d.id,d.type?'weekly':'daily',d.level_id+' '+(d.name||'(deleted)'),new Date(d.start_ts*1000).toLocaleString()])))};
  m.append(h('div',{class:'card'},h('div',{class:'row'},id,ty,h('button',{class:'btn',on:{click:async()=>{try{await api('POST','daily',{level_id:+id.value,type:+ty.value});toast(msg,'queued');load()}catch(e){toast(msg,e.message,1)}}}},'Queue level'),msg),
    h('p',{class:'dim'},'Levels are queued one after another: each daily lasts 24h, each weekly 7 days.')),h('div',{class:'card'},box));load()}


async function Packs(m){
  const msg=h('span',{class:'dim'});
  const box=h('div');
  const name=h('input',{type:'text',placeholder:'pack name'});
  const levels=h('input',{type:'text',placeholder:'level ids e.g. 1,2,3'});
  const stars=h('input',{type:'number',placeholder:'stars',style:'width:90px'});
  const coins=h('input',{type:'number',placeholder:'coins',style:'width:90px'});
  const diff=h('input',{type:'number',placeholder:'diff 0-7',style:'width:90px'});
  const load=async()=>{
    const rows=await api('GET','mappacks');
    box.replaceChildren(table(
      ['ID','Name','Levels','Stars','Coins','Diff',''],
      rows.map(r=>[r.id,r.name,r.levels,r.stars,r.coins,r.difficulty,
        h('button',{class:'btn ghost',on:{click:async()=>{await api('POST','mappacks/'+r.id+'/delete',{});load()}}},'Delete')])
    ));
  };
  const addBtn=h('button',{class:'btn',on:{click:async()=>{
    try{
      await api('POST','mappacks',{name:name.value,levels:levels.value,stars:+stars.value||0,coins:+coins.value||0,difficulty:+diff.value||0});
      name.value='';levels.value='';load();msg.textContent='saved';
    }catch(e){msg.textContent=e.message}
  }}},'Add');
  m.append(
    h('div',{class:'card'},
      h('b',{},'Map packs'),
      h('p',{class:'dim'},'Shown in-game under Map Packs. Levels must already exist on the server.'),
      h('div',{class:'row'},name,levels,stars,coins,diff,addBtn),
      msg
    ),
    h('div',{class:'card'},box)
  );
  load();
}

async function Gauntlets(m){
  const msg=h('span',{class:'dim'});
  const box=h('div');
  const names={1:'Fire',2:'Ice',3:'Poison',4:'Shadow',5:'Lava',6:'Bonus',7:'Chaos',8:'Demon',9:'Time',10:'Crystal',11:'Magic',12:'Spike',13:'Monster',14:'Doom',15:'Death'};
  const id=h('input',{type:'number',placeholder:'id (1=Fire)',style:'width:120px'});
  const lv=[1,2,3,4,5].map(i=>h('input',{type:'number',placeholder:'lvl'+i,style:'width:80px'}));
  const load=async()=>{
    const rows=await api('GET','gauntlets');
    box.replaceChildren(table(
      ['ID','Name','L1','L2','L3','L4','L5',''],
      rows.map(r=>[r.id,names[r.id]||('#'+r.id),r.level1,r.level2,r.level3,r.level4,r.level5,
        h('button',{class:'btn ghost',on:{click:async()=>{await api('POST','gauntlets/'+r.id+'/delete',{});load()}}},'Delete')])
    ));
  };
  const saveBtn=h('button',{class:'btn',on:{click:async()=>{
    try{
      const body={id:+id.value};
      lv.forEach((el,i)=>{body['level'+(i+1)]=+el.value||0});
      await api('POST','gauntlets',body);
      load();msg.textContent='saved';
    }catch(e){msg.textContent=e.message}
  }}},'Save');
  m.append(
    h('div',{class:'card'},
      h('b',{},'Gauntlets'),
      h('p',{class:'dim'},'Client uses fixed IDs (1=Fire through 15=Death). Set five level IDs per gauntlet.'),
      h('div',{class:'row'},id,...lv,saveBtn),
      msg
    ),
    h('div',{class:'card'},box)
  );
  load();
}

async function Lists(m){
  const box=h('div');
  const load=async()=>{
    const rows=await api('GET','lists');
    box.replaceChildren(table(
      ['ID','Name','Creator','Levels','DL','Likes','Feat',''],
      rows.map(r=>[r.id,r.name,r.username||r.account_id,r.levels,r.downloads,r.likes,r.featured?'yes':'',
        h('button',{class:'btn ghost',on:{click:async()=>{await api('POST','lists/'+r.id+'/delete',{});load()}}},'Delete')])
    ));
  };
  m.append(
    h('div',{class:'card'},
      h('b',{},'Level lists'),
      h('p',{class:'dim'},'User-created lists from the game. You can delete them here.')
    ),
    h('div',{class:'card'},box)
  );
  load();
}

async function Quests(m){
  const msg=h('span',{class:'dim'});
  const box=h('div');
  const type=h('select',{},h('option',{value:1},'Orbs (1)'),h('option',{value:2},'Coins (2)'),h('option',{value:3},'Stars (3)'));
  const amount=h('input',{type:'number',placeholder:'amount',style:'width:90px'});
  const reward=h('input',{type:'number',placeholder:'reward',style:'width:90px'});
  const name=h('input',{type:'text',placeholder:'name'});
  const load=async()=>{
    const rows=await api('GET','quests');
    box.replaceChildren(table(
      ['ID','Type','Amount','Reward','Name',''],
      rows.map(r=>[r.id,r.type,r.amount,r.reward,r.name,
        h('button',{class:'btn ghost',on:{click:async()=>{await api('POST','quests/'+r.id+'/delete',{});load()}}},'Delete')])
    ));
  };
  const addBtn=h('button',{class:'btn',on:{click:async()=>{
    try{
      await api('POST','quests',{type:+type.value,amount:+amount.value||1,reward:+reward.value||10,name:name.value||'Quest'});
      load();msg.textContent='saved';
    }catch(e){msg.textContent=e.message}
  }}},'Add');
  m.append(
    h('div',{class:'card'},
      h('b',{},'Quests'),
      h('p',{class:'dim'},'Up to 3 quests are sent to the client. Leave empty to use built-in defaults.'),
      h('div',{class:'row'},type,amount,reward,name,addBtn),
      msg
    ),
    h('div',{class:'card'},box)
  );
  load();
}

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
