/* Development-only renderer for the verified original G4 pitch-tracking UI.
 * Reads exact local source event bytes; never authors or substitutes music.
 * Native timing and scoring equivalence are explicitly still under review.
 */
window.installSingingPreview=async function(Module){
  const canvas=document.getElementById('singingArt'),ctx=canvas.getContext('2d',{alpha:false});
  const read=r=>{const b=Module.FS.readFile('/'+r.path);if(b.length!==r.bytes)throw Error('Singing source extent');return b};
  const bytes=Module.FS.readFile('/assets/singing/source.json');
  const source=JSON.parse(new TextDecoder('utf8',{fatal:true}).decode(bytes));
  if(source.schema!==1||source.source_game!=='g4'||source.tempo!==140||source.ticks_per_beat!==48)throw Error('Invalid native singing resource');
  const images=new Map();
  for(const [name,ref] of Object.entries(source.textures)){
    const raw=read(ref);if(raw.length!==ref.width*ref.height*4)throw Error('Native singing texture extent');
    const c=document.createElement('canvas');c.width=ref.width;c.height=ref.height;
    c.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(raw),ref.width,ref.height),0,0);images.set(name,c);
  }
  const chart=read(source.song);if(chart.length!==1096)throw Error('Missing original song events');const view=new DataView(chart.buffer,chart.byteOffset,chart.byteLength);
  const notes=[];let tick=source.intro_ticks;
  for(let i=0;i<chart.length;i+=8){const lane=view.getUint32(i,true),length=view.getUint16(i+4,true),gap=view.getUint16(i+6,true);if(!gap){if(i!==chart.length-8)throw Error('Early native end');break}if(lane>4||!length)throw Error('Invalid native event');notes.push({lane,length,start:tick,hit:0,seen:0});tick+=length+gap}
  if(notes.length!==136)throw Error('Incomplete native source events');
  let lane=0,pressed=false,manual=null,previous=-1,started=performance.now(),running=true,pointerId=null;
  let audio=null,audioUrl=null;
  if(source.audio){
    audioUrl=URL.createObjectURL(new Blob([read(source.audio)],{type:source.audio.mime}));
    audio=new Audio(audioUrl);audio.preload='auto';audio.loop=false;audio.muted=new URLSearchParams(location.search).has('mute');
    // The source performance has 75 ms of preserved native silence before its onset.
    // Sync the exact local source event clock to the actual media time, never a generated track.
    audio.play().catch(()=>{});
  }
  function resumeAudio(){if(audio&&audio.paused&&!audio.ended)audio.play().catch(()=>{})}

  const pixelsPerTick=1,rate=source.tempo*source.ticks_per_beat/60,line=42;
  const draw=(n,x,y)=>{const t=images.get(n);if(!t)throw Error('Missing native sprite '+n);ctx.drawImage(t,x,y)};
  function drawCursor(prefix){draw('sing_cursor_'+prefix,0,lane*48-8);draw('sing_cursor_'+String(Number(prefix)+1).padStart(2,'0'),256,lane*48-8)}
  function noteSprite(note,now){
    const x=Math.round(line+(note.start-now)*pixelsPerTick),w=note.length+1,y=note.lane*48-7;
    if(x+w<0||x>320)return;
    const color=now<note.start?'green':note.hit>0?'yellow':'gray';
    const name='onpu_button_'+color+'_';
    if(w<=24){draw(name+'00',x-4,y);return}
    const first=images.get(name+'01'),mid=images.get(name+'02'),cap=images.get(name+'03');
    ctx.save();ctx.beginPath();ctx.rect(x,y,w,64);ctx.clip();ctx.drawImage(first,x-4,y);
    const midWidth=Math.max(0,w-28);if(midWidth)ctx.drawImage(mid,0,0,32,64,x+24,y,midWidth,64);ctx.drawImage(cap,x+w-8,y);ctx.restore();
  }
  function render(now){
    now=Math.max(0,now);if(previous>=0&&now>=previous){
      for(const n of notes){const start=Math.max(previous,n.start),end=Math.min(now,n.start+n.length);if(end>start){n.seen+=end-start;if(pressed&&lane===n.lane)n.hit+=end-start}}
    }
    previous=now;ctx.imageSmoothingEnabled=false;ctx.fillStyle='black';ctx.fillRect(0,0,320,240);draw('singminigame_bg_00',0,-8);draw('singminigame_bg_01',256,-8);drawCursor('02');
    for(const n of notes)noteSprite(n,now);drawCursor('00');
    window.previewSinging.lane=lane;window.previewSinging.pressed=pressed;window.previewSinging.sourceTick=now;window.previewSinging.hitCount=notes.filter(n=>n.hit>0).length;window.previewSinging.visible=notes.filter(n=>line+(n.start-now)<320&&line+(n.start-now+n.length)>0).length;
    window.previewSinging.finished=now>tick+320;
  }
  // The source lower screen retains the selected lane on release. Explicit
  // pointer capture preserves the held-drag behavior beyond the canvas boundary.
  const setLane=e=>{const r=canvas.getBoundingClientRect();lane=Math.max(0,Math.min(4,Math.floor((e.clientY-r.top)*240/r.height/48)))};
  canvas.addEventListener('pointerdown',e=>{if(pointerId!==null)return;e.preventDefault();pointerId=e.pointerId;canvas.setPointerCapture(pointerId);pressed=true;setLane(e);resumeAudio()});
  canvas.addEventListener('pointermove',e=>{if(e.pointerId===pointerId)setLane(e)});
  for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,e=>{if(e.pointerId===pointerId){pressed=false;pointerId=null}});
  canvas.addEventListener('keydown',e=>{if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();resumeAudio();lane=Math.max(0,Math.min(4,lane+(e.key==='ArrowUp'?-1:1)));pressed=true}});
  canvas.addEventListener('keyup',e=>{if(e.key==='ArrowUp'||e.key==='ArrowDown')pressed=false});canvas.addEventListener('blur',()=>{pressed=false;pointerId=null});
  window.previewSinging={ready:true,nativeEvents:notes.length,source:'sound01.dat',audioElement:audio,lane,pressed:false,sourceTick:0,hitCount:0,visible:0,finished:false,setTickForTest(t){manual=t;previous=-1;render(t)},advanceTicksForTest(t){if(manual===null||t<manual)throw Error("Invalid test clock");manual=t;render(t)}};
  function frame(){if(!running)return;render(manual===null?(audio?Math.max(0,audio.currentTime-source.audio.chart_zero_seconds)*rate:(performance.now()-started)*rate/1000):manual);requestAnimationFrame(frame)}
  frame();
  return ()=>{running=false;if(audio){audio.pause();audio.removeAttribute("src");audio.load();URL.revokeObjectURL(audioUrl)}};
};
