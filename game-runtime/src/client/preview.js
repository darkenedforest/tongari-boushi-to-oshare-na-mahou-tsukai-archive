/* Technical preview ONLY: no production sign-in, quests, title assets, or downloads. */
const el=id=>document.getElementById(id);
let ready=false,openingActive=false;
const query=new URLSearchParams(location.search),wantsCreator=query.has("creator"),femaleCreator=wantsCreator&&query.has("female"),wantsTitle=!wantsCreator&&query.has("title"),wantsOpening=!wantsCreator&&!wantsTitle&&query.has("opening"),wantsSinging=!wantsCreator&&!wantsTitle&&!wantsOpening&&query.has("singing");
if(wantsOpening||wantsCreator||wantsTitle)el("canvas").style.visibility="hidden";let greetings={},font={glyphs:{}};
const art=new Image(),arrow=new Image();
art.src='original-dialogue.png';arrow.src='original-arrow.png';
const dialogueAssets=Promise.all([fetch('greetings.json').then(r=>r.json()).then(d=>greetings=d),fetch('original-font.json').then(r=>r.json()).then(d=>font=d),art.decode(),arrow.decode()]);
function glyphLine(ctx,value,x,y,maxX=238){
  for(const ch of value){
    const g=font.glyphs[ch]||font.glyphs['?'];
    if(!g)continue;
    if(x+g.advance>maxX)break;
    for(let i=0;i<g.bits.length;i++)if(g.bits[i]==='1'&&i%9<g.width)ctx.fillRect(x+g.left+i%9,y+Math.floor(i/9),1,1);
    x+=g.advance;
  }
  return x;
}
function wrap(value,limit=185){
  const lines=[];for(const part of value.replaceAll('▼','\n').replaceAll('§','').split('\n')){
    let line='',width=0;for(const ch of part){const advance=(font.glyphs[ch]||font.glyphs['?'])?.advance||5;if(width+advance>limit){lines.push(line);line='';width=0}line+=ch;width+=advance;}lines.push(line);
  }return lines;
}
function renderDialogue(g){
  const name=g?.speaker||'',speech=g?.en||g?.ja||'Not yet available.';
  el('speaker').textContent=name;el('speech').textContent=speech;
  const ctx=el('dialogArt').getContext('2d');ctx.imageSmoothingEnabled=false;ctx.clearRect(0,0,256,71);ctx.drawImage(art,0,0);
  ctx.fillStyle='#f80048';const nameWidth=[...name].reduce((sum,ch)=>sum+((font.glyphs[ch]||font.glyphs['?'])?.advance||5),0);glyphLine(ctx,name,Math.max(3,Math.floor((96-nameWidth)/2)),1,94);ctx.fillStyle='#187088';
  const lines=wrap(speech);for(let i=0;i<Math.min(3,lines.length);i++)glyphLine(ctx,lines[i],49,19+16*i,237);
  ctx.drawImage(arrow,221,52);el('dialog').hidden=false;el('dialog').focus();
}
const loadedPacks=new Map();
let packManifest=null;
window.previewDownloads={groups:[],compressedBytes:0,rawBytes:0};
const base=new URL('packs/',location.href);
async function loadManifest(){
  if(!packManifest){
    const response=await fetch(new URL('manifest.json',base));
    if(!response.ok)throw Error('Missing asset directory');
    packManifest=await response.json();
    if(packManifest.schema!==1||packManifest.encoding!=='gzip')throw Error('Unsupported asset directory');
  }
  return packManifest;
}
async function loadPack(group){
  if(loadedPacks.has(group))return loadedPacks.get(group);
  const pending=(async()=>{
    const manifest=await loadManifest(),info=manifest.groups[group];
    if(!info||!/^[-a-z0-9]+-[-a-f0-9]+\.pack\.gz$/.test(info.file))throw Error('Invalid asset group');
    const response=await fetch(new URL(info.file,base));
    if(!response.ok)throw Error('Could not fetch '+group);
    const encoded=await response.arrayBuffer();
    if(encoded.byteLength!==info.compressed_bytes)throw Error('Incomplete asset group');
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',encoded)),v=>v.toString(16).padStart(2,'0')).join('');
    if(digest!==info.sha256)throw Error('Asset hash mismatch');
    const raw=new Uint8Array(await new Response(new Blob([encoded]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
    if(raw.length<4)throw Error('Invalid asset group');
    const length=new DataView(raw.buffer,raw.byteOffset,4).getUint32(0,true);
    if(length>raw.length-4)throw Error('Invalid asset directory size');
    const files=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw.subarray(4,4+length)));
    if(!Array.isArray(files)||files.length!==info.files||raw.length-4-length!==info.raw_bytes)throw Error('Invalid asset pack extent');
    let offset=0;const seen=new Set();
    for(const row of files){
      if(typeof row.path!=='string'||!row.path.startsWith('assets/')||row.path.split('/').some(p=>!p||p==='.'||p==='..')||
        row.path.includes('\\')||seen.has(row.path)||row.offset!==offset||!Number.isSafeInteger(row.bytes)||row.bytes<0||
        offset+row.bytes>info.raw_bytes)throw Error('Invalid asset entry');
      seen.add(row.path);offset+=row.bytes;
    }
    if(offset!==info.raw_bytes)throw Error('Incomplete asset directory');
    for(const row of files){
      const path='/'+row.path;
      Module.FS.mkdirTree(path.slice(0,path.lastIndexOf('/')));
      const begin=4+length+row.offset;
      Module.FS.writeFile(path,raw.subarray(begin,begin+row.bytes),{canOwn:true});
    }
    window.previewDownloads.groups.push(group);
    window.previewDownloads.compressedBytes+=encoded.byteLength;
    window.previewDownloads.rawBytes+=info.raw_bytes;
  })();
  loadedPacks.set(group,pending);
  return pending;
}
function loadingFailed(error){
  console.error(error);
  el('status').textContent='Could not load original world. Reload to retry.';
  el('interact').hidden=true;el('touch').hidden=true;
}
var Module={canvas:el('canvas'),printErr:console.error,onAbort:reason=>el('status').textContent='Runtime stopped: '+reason,locateFile:p=>new URL(p,location.href).href,
  preRun:[()=>{Module.addRunDependency('original-assets');loadPack('boot').then(()=>Module.removeRunDependency('original-assets')).catch(loadingFailed)}]};

function call(name,types=[],args=[]){if(ready&&!openingActive)Module.ccall(name,null,types,args)}
const wantsMall=query.has("mall"),wantsPlaza=query.has("plaza");
function startTownPreview(){openingActive=false;el('status').hidden=false;el('openingContinue').hidden=true;el('interact').hidden=false;el('touch').hidden=false;call('tbo_local_start',['string','number','number','number','number','number'],wantsMall?['Apprentice',0,1001,0,0,-2.5]:wantsPlaza?['Apprentice',0,1000,76,3,13]:['Apprentice',0,14,15,0,8]);el('canvas').focus()}
el('openingContinue').onclick=startTownPreview;
function startOpeningPreview(){
  openingActive=true;el('interact').hidden=true;el('touch').hidden=true;el('status').hidden=false;
  el('status').textContent='Loading original opening room.';
  loadPack('opening').then(()=>{
    if(Module.ccall('tbo_opening_start','number',[],[])!==1)throw Error('Opening initialization failed');
    el('status').hidden=true;requestAnimationFrame(()=>requestAnimationFrame(()=>{el('canvas').style.visibility='visible';el('canvas').focus()}));
    setTimeout(()=>{if(openingActive)el('openingContinue').hidden=false},5000);
  }).catch(loadingFailed);
}

window.gameEvent=(event,raw)=>{
  let data;try{data=JSON.parse(raw)}catch{data=raw}
  if(event==='ready'){
    ready=true;
    // Local pre-release entry into the actual opening renderer. The title and
    // approved enrollment dialogue will call this same path later; do not
    // fabricate either or force incomplete enrollment on the town preview.
    if(wantsCreator){
      openingActive=true;el('interact').hidden=true;el('touch').hidden=true;el('status').textContent='Loading original character creator.';
      Promise.all([loadPack('creator-ui'),loadPack(femaleCreator?'creator-female-appearance':'creator-appearance'),dialogueAssets]).then(()=>window.installCreatorControls(Module,glyphLine,femaleCreator)).then(()=>{el('status').hidden=true;el('creatorPreview').hidden=false}).catch(loadingFailed);
    }else if(wantsTitle){
      openingActive=true;el('interact').hidden=true;el('touch').hidden=true;el('status').textContent='Loading original title.';
      Promise.all([loadPack('title'),loadManifest().then(m=>m.groups['singing-resident']?loadPack('singing-resident'):null),dialogueAssets]).then(()=>window.installTitlePreview(Module,glyphLine)).then(dispose=>{
        el('status').hidden=true;el('titlePreview').hidden=false;
        el('titleStart').onclick=()=>{el('titleStart').disabled=true;el('titlePreview').hidden=true;dispose();startOpeningPreview()};
      }).catch(loadingFailed);
    }else if(wantsSinging){
      document.body.classList.add("singing");
      const portrait=matchMedia("(max-aspect-ratio: 1/1)");
      Module.ccall("tbo_singing_start",null,["number"],[portrait.matches?1:0]);
      portrait.addEventListener("change",e=>Module.ccall("tbo_singing_resize",null,["number"],[e.matches?1:0]));
      Promise.all([loadPack('singing'),loadPack('singing-resident')]).then(()=>{if(Module.ccall('tbo_singing_audience','number',[],[])!==1)throw Error('Original singing resident could not load');return window.installSingingPreview(Module)}).then(()=>{el("singingPreview").hidden=false;el("singingArt").focus()}).catch(loadingFailed);
    }else if(wantsOpening){
      startOpeningPreview();
    }else startTownPreview();
  }else if(event==='world'){
    window.previewState=data;
    if(data.loading_scene>=0){el('status').textContent='Loading original area…';el('interact').hidden=true;el('touch').hidden=true;return}
    if(el('dialog').hidden){el('interact').hidden=false;el('touch').hidden=false}
    el('status').textContent='Development preview • Scene '+data.scene+' • WASD / arrows / E';
  }else if(event==='scene_assets'){
    loadManifest().then(manifest=>{
      const group=manifest.scenes[String(data.scene)];
      if(!group)throw Error('No asset group for scene '+data.scene);
      return loadPack(group);
    }).then(()=>{
      if(Module.ccall('tbo_scene_ready','number',['number'],[data.scene])!==1)throw Error('Scene initialization failed');
    }).catch(loadingFailed);
  }else if(event==='interaction'){
    dialogueAssets.then(()=>renderDialogue(greetings[data.id])).catch(console.error);
    el('dialog').hidden=false;el('status').hidden=true;el('touch').hidden=true;el('interact').hidden=true;el('dialog').focus();
  }else if(event==='hint'){
    el('status').textContent='Move closer to a character or doorway.';
  }else if(event==='error'){
    el('status').textContent='Runtime error: '+raw;
  }
};
el('interact').onclick=()=>call('tbo_interact');
el('close').onclick=()=>{el('dialog').hidden=true;el('status').hidden=false;el('touch').hidden=false;el('interact').hidden=false;call('tbo_local_resume');el('canvas').focus()};
el('dialog').addEventListener('keydown', e=>{if(!e.repeat&&['Enter',' ','e','E'].includes(e.key)&&e.target===el('dialog')){e.preventDefault();el('close').click()}});
for(const button of document.querySelectorAll('[data-axis]')){
  const axis=button.dataset.axis.split(',').map(Number);
  button.addEventListener('pointerdown',e=>{e.preventDefault();button.setPointerCapture(e.pointerId);call('tbo_axis',['number','number'],axis)});
  for(const ev of ['pointerup','pointercancel','lostpointercapture'])button.addEventListener(ev,()=>call('tbo_axis',['number','number'],[0,0]));
}
