/* Technical preview ONLY: no production sign-in, quests, title assets, or downloads. */
const el=id=>document.getElementById(id);
let ready=false;let greetings={},font={glyphs:{}};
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
var Module={canvas:el('canvas'),printErr:console.error,onAbort:reason=>el('status').textContent='Runtime stopped: '+reason,locateFile:p=>new URL(p,location.href).href};
function call(name,types=[],args=[]){if(ready)Module.ccall(name,null,types,args)}
window.gameEvent=(event,raw)=>{
  let data;try{data=JSON.parse(raw)}catch{data=raw}
  if(event==='ready'){
    ready=true;el('interact').hidden=false;
    call('tbo_local_start',['string','number','number','number','number','number'],['Apprentice',0,14,15,0,8]);el('canvas').focus();
  }else if(event==='world'){
    window.previewState=data;el('status').textContent='Development preview • Scene '+data.scene+' • WASD / arrows / E';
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
