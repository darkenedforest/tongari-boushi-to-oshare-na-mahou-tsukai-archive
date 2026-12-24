/* Actual source-native lower control component, independent of unfinished enrollment.
   Local dev route only; confirmation records selected options in memory, no new
   player, account or quest flags are created. */
window.installCreatorControls=async function(Module,glyphLine,female=false){
  const read=path=>Module.FS.readFile('/'+path);
  const info=JSON.parse(new TextDecoder('utf8',{fatal:true}).decode(read('assets/creator/ui.json')));
  const controls=female?info.female_controls:info.controls;
  document.querySelector('#creatorPreview > p:first-child').textContent='Character creator development preview · '+(female?'female':'male')+' options';
  if(info.schema!==1||info.native_size.join(',')!=='320,240'||controls?.length!==42)throw Error('Creator source metadata invalid');
  async function bitmap(ref){
    const bytes=read(ref.path),digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
    if(digest!==ref.sha256)throw Error('Creator asset hash mismatch');
    const image=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
    if(image.width!==ref.width||image.height!==ref.height)throw Error('Creator asset size mismatch');
    return image;
  }
  const [shell,atlas,upper]=await Promise.all([bitmap(info.shell),bitmap(info.atlas),bitmap(info.upper)]);
  const area=document.getElementById('creatorControls'),canvas=document.getElementById('creatorArt'),ctx=canvas.getContext('2d',{alpha:false});
  const upperCtx=document.getElementById('creatorTopArt').getContext('2d',{alpha:false});
  const avatar=window.createCreatorAvatar(Module,document.getElementById('creatorAvatar'),female);
  const groups=['hair','face','haircolor','skin','song'],selected=Object.fromEntries(groups.map(g=>[g,0]));
  const limits={hair:10,face:12,haircolor:8,skin:8,song:4},buttonByKey=new Map();
  for(const group of groups){
    const rows=controls.filter(c=>c.group===group);
    if(rows.length!==limits[group]||rows.some(c=>!Number.isInteger(c.index)||c.index<0||c.index>=limits[group])||new Set(rows.map(c=>c.index)).size!==limits[group])throw Error('Creator choice directory invalid '+group);
  }
  function sprite(name,x,y,target=ctx){
    const r=info.sprites[name];
    if(!r||r.x<0||r.y<0||r.x+r.width>atlas.width||r.y+r.height>atlas.height)throw Error('Creator sprite missing '+name);
    target.drawImage(atlas,r.x,r.y,r.width,r.height,x-r.width/2,y-r.height/2,r.width,r.height);
  }
  function model(){
    return Object.fromEntries(groups.map(g=>[g,controls.find(c=>c.group===g&&c.index===selected[g]).source]));
  }
  function drawUpper(){
    upperCtx.imageSmoothingEnabled=false;upperCtx.drawImage(upper,0,0);
    upperCtx.fillStyle='#924627';glyphLine(upperCtx,'Apprentice',170,18,245);
    upperCtx.fillStyle='#fff3dc';glyphLine(upperCtx,'Hair',61,62,98);glyphLine(upperCtx,'Face',292,108,331);glyphLine(upperCtx,'Voice',77,149,125);glyphLine(upperCtx,'Rotate',182,220,225);
    const anchors={hair:female?'Nul_hair_g':'Nul_hair_b',face:female?'Nul_face_g':'Nul_face_b',haircolor:'Nul_haircolor',skin:'Nul_facecolor',song:'Nul_song'};
    for(const group of groups){
      const c=controls.find(c=>c.group===group&&c.index===selected[group]),p=info.upper_anchors[anchors[group]];
      sprite(c.texture,p.x,p.y,upperCtx);
    }
  }
  let highlight=false,cursorControl=controls.find(c=>c.group==="hair"&&c.index===0);
  function render(){
    ctx.imageSmoothingEnabled=false;ctx.drawImage(shell,0,0);ctx.fillStyle='#fff3dc';
    // Short translated interface captions, using the game's existing glyph atlas.
    glyphLine(ctx,'Hair',47,31,106);glyphLine(ctx,'Face',47,104,106);glyphLine(ctx,'Voice',47,177,106);
    for(const c of controls){
      sprite(c.texture,c.x,c.y);
      if(selected[c.group]===c.index)sprite(c.selected,c.x,c.y);
      buttonByKey.get(c.group+':'+c.index).setAttribute('aria-pressed',String(selected[c.group]===c.index));
    }
    const conf=highlight?info.confirm.highlight:info.confirm.normal;
    sprite(conf[0],info.confirm.x,info.confirm.y);sprite(conf[1],info.confirm.x,info.confirm.y-1);
    if(cursorControl&&!highlight)sprite(info.cursor.sprite,cursorControl.x+info.cursor.offset[0],cursorControl.y+info.cursor.offset[1]);
    window.previewCreatorSelection={indices:{...selected},source:model()};avatar.select(window.previewCreatorSelection.source);drawUpper();
  }
  function place(button,x,y,w,h){
    button.style.left=(100*(x-w/2)/320)+'%';button.style.top=(100*(y-h/2)/240)+'%';
    button.style.width=(100*w/320)+'%';button.style.height=(100*h/240)+'%';area.append(button);
  }
  const labels={hair:'Hairstyle',face:'Face',haircolor:'Hair color',skin:'Skin color',song:'Singing voice'};
  for(const c of controls){
    const b=document.createElement('button');b.type='button';b.setAttribute('aria-label',labels[c.group]+' '+(c.group==='song'?String.fromCharCode(65+c.index):c.index+1));
    b.dataset.group=c.group;b.dataset.index=String(c.index);
    const choose=()=>{cursorControl=c;selected[c.group]=c.index;window.previewCreatorConfirmed=null;document.getElementById('creatorStatus').textContent='';render()};
    b.addEventListener('click',choose);
    b.addEventListener('focus',()=>{cursorControl=c;render()});
    b.addEventListener('keydown',ev=>{
      if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(ev.key))return;
      ev.preventDefault();const axis=ev.key==='ArrowLeft'||ev.key==='ArrowRight'?'x':'y',sign=ev.key==='ArrowLeft'||ev.key==='ArrowUp'?-1:1;
      const other=axis==='x'?'y':'x';
      const next=controls.filter(d=>d.group===c.group&&d[other]===c[other]&&(d[axis]-c[axis])*sign>0).sort((a,b)=>Math.abs(a[axis]-c[axis])-Math.abs(b[axis]-c[axis]))[0];
      if(next)buttonByKey.get(next.group+':'+next.index).focus();
    });
    buttonByKey.set(c.group+':'+c.index,b);
    const small=c.group==='haircolor'||c.group==='skin';place(b,c.x,c.y,small?20:26,small?19:26);
  }
  const ok=document.createElement('button');ok.type='button';ok.setAttribute('aria-label','Confirm character choices');
  ok.addEventListener('pointerenter',()=>{highlight=true;render()});ok.addEventListener('pointerleave',()=>{highlight=false;render()});
  ok.addEventListener('focus',()=>{highlight=true;render()});ok.addEventListener('blur',()=>{highlight=false;render()});
  ok.addEventListener('click',()=>{window.previewCreatorConfirmed=JSON.parse(JSON.stringify(window.previewCreatorSelection));document.getElementById('creatorStatus').textContent='Choices recorded for this development preview.'});
  place(ok,info.confirm.x,info.confirm.y,62,30);
  document.getElementById('creatorRotateLeft').addEventListener('click',()=>avatar.rotate(-Math.PI/6));
  document.getElementById('creatorRotateRight').addEventListener('click',()=>avatar.rotate(Math.PI/6));
  render();
};
