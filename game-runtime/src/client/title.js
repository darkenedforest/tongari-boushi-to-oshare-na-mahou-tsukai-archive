/* Actual source title scene, loaded only for the local title preview. Source
   geometry and exact native camera are not a screenshot. No quest or account
   behavior is implied by the title transition. */
window.installTitlePreview=async function(Module,glyphLine){
  const canvas=document.getElementById('titleScene'),gl=canvas.getContext('webgl2',{alpha:true,premultipliedAlpha:false,antialias:false,preserveDrawingBuffer:true});
  if(!gl)throw Error('WebGL2 required for source title');
  const text=data=>new TextDecoder('utf8',{fatal:true}).decode(data);
  const read=ref=>{const b=Module.FS.readFile('/'+ref.path);if(b.length!==ref.bytes)throw Error('Title asset extent mismatch');return b};
  const a=JSON.parse(text(Module.FS.readFile('/assets/title/scene.json')));
  if(a.schema!==2||a.source_game!=='g4'||!a.camera_mvp_matrices?.[0])throw Error('Missing title source');
  const geometry=read(a.geometry),resources=[],textures=new Map(),program=gl.createProgram();
  function shader(kind,ref){const s=gl.createShader(kind);gl.shaderSource(s,text(read(ref)));gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));gl.attachShader(program,s);return s}
  const vs=shader(gl.VERTEX_SHADER,a.shaders.vs),fs=shader(gl.FRAGMENT_SHADER,a.shaders.fs);
  gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));gl.deleteShader(vs);gl.deleteShader(fs);gl.useProgram(program);
  const u=n=>gl.getUniformLocation(program,n);
  for(const [key,row] of Object.entries(a.textures)){
    const b=read(row);if(b.length!==row.width*row.height*4)throw Error('Invalid title texture');
    const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,row.width,row.height,0,gl.RGBA,gl.UNSIGNED_BYTE,b);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAX_LEVEL,0);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);textures.set(key,t);
  }
  const draws=a.draws.map(d=>{
    if(d.vertex_stride!==9||d.index_count%3||d.vertex_offset+d.vertex_count*36>geometry.length||d.index_offset+d.index_count*4>geometry.length||!textures.has(d.texture))throw Error('Invalid title draw');
    const vao=gl.createVertexArray(),vb=gl.createBuffer(),ib=gl.createBuffer();
    gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,vb);gl.bufferData(gl.ARRAY_BUFFER,geometry.subarray(d.vertex_offset,d.vertex_offset+d.vertex_count*36),gl.STATIC_DRAW);
    for(const [loc,size,off] of [[0,3,0],[1,2,12],[2,4,20]]){gl.vertexAttribPointer(loc,size,gl.FLOAT,false,36,off);gl.enableVertexAttribArray(loc)}
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ib);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,geometry.subarray(d.index_offset,d.index_offset+d.index_count*4),gl.STATIC_DRAW);
    resources.push({vao,vb,ib});return {...d,vao};
  });
  gl.viewport(0,0,400,240);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LESS);gl.uniform1i(u('source_texture'),0);gl.uniform1i(u('secondary_texture'),1);
  gl.uniformMatrix4fv(u('model_matrix'),false,[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]);gl.uniform1i(u('field_mode'),0);gl.uniform1i(u('layered'),0);gl.uniform1f(u('fade'),0);gl.uniform1f(u('instance_opacity'),1);gl.uniform1f(u('floor_low'),-100);gl.uniform1f(u('floor_high'),100);gl.uniform1i(u('character_draw'),1);
  const wrap=n=>n===0?gl.CLAMP_TO_EDGE:n===3?gl.MIRRORED_REPEAT:gl.REPEAT;
  const identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],camera=a.camera_mvp_matrices[0];
  const multiply=(x,y)=>{const r=new Float32Array(16);for(let col=0;col<4;col++)for(let row=0;row<4;row++)for(let k=0;k<4;k++)r[col*4+row]+=x[k*4+row]*y[col*4+k];return r};
  function state(d){
    if(d.blend){gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false)}else{gl.disable(gl.BLEND);gl.depthMask(true)}
    if(d.cull==='BackFace'){gl.enable(gl.CULL_FACE);gl.cullFace(gl.BACK)}else gl.disable(gl.CULL_FACE);
    gl.uniform1f(u('alpha_cutoff'),d.alpha_test_raw[0]&1?.5:0);gl.uniform1i(u('source_unlit'),d.source_unlit?1:0);
  }
  function bindTexture(unit,t,d){
    gl.activeTexture(unit);gl.bindTexture(gl.TEXTURE_2D,t);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,wrap(d.wrap_u));gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,wrap(d.wrap_v));
  }
  let actor=null;
  if(a.actor){
    const spec=a.actor,model=JSON.parse(text(read(spec.model))),data=read(model.geometry),local=new Map();
    if(model.id!=='g4.npc1155'||spec.positions.length!==21||!spec.positions.every((p,i)=>p.length===4&&p.every(Number.isFinite)&&(!i||p[0]>spec.positions[i-1][0])))throw Error('Invalid native title actor trace');
    for(const [key,row] of Object.entries(model.textures)){
      const bytes=read(row);if(bytes.length!==row.width*row.height*4)throw Error('Title actor texture extent');
      const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,row.width,row.height,0,gl.RGBA,gl.UNSIGNED_BYTE,bytes);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAX_LEVEL,0);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);local.set(key,t);textures.set('actor:'+key,t);
    }
    let offset=0;
    const parts=model.draws.map(d=>{
      const n=d.vertex_count;if(d.vertex_stride!==14||d.index_count%3||d.vertex_offset+n*56>data.length||d.index_offset+d.index_count*4>data.length||!local.has(d.texture)||!local.has(d.texture2))throw Error('Invalid title actor mesh');
      const vertices=new Float32Array(data.slice(d.vertex_offset,d.vertex_offset+n*56).buffer),vao=gl.createVertexArray(),vb=gl.createBuffer(),ib=gl.createBuffer();
      gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,vb);gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.DYNAMIC_DRAW);
      for(const [loc,size,off] of [[0,3,0],[1,2,12],[2,4,20],[3,2,36],[4,3,44]]){gl.vertexAttribPointer(loc,size,gl.FLOAT,false,56,off);gl.enableVertexAttribArray(loc)}
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ib);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,data.slice(d.index_offset,d.index_offset+d.index_count*4),gl.STATIC_DRAW);
      resources.push({vao,vb,ib});const part={...d,vao,vb,vertices,offset,n};offset+=n;return part;
    });
    const motions={};
    for(const gait of ['walk','idle']){
      const clip=model['npc_'+gait],pose=new Float32Array(read(clip).slice().buffer);
      if(clip.vertex_count!==offset||pose.length!==clip.sample_count*offset*6)throw Error('Title actor source gait extent');
      motions[gait]={clip,pose};
    }
    actor={spec,parts,local,motions,vertexCount:offset};
  }
  function drawActor(frame){
    if(!actor)return null;
    const {spec,parts,local,motions,vertexCount}=actor,points=spec.positions;
    if(frame<points[0][0])return null;
    let i=points.findIndex((p,j)=>j>0&&p[0]>=frame);if(i<0)i=points.length-1;
    const q=points[i-1],r=points[i],f=Math.max(0,Math.min(1,(frame-q[0])/(r[0]-q[0]))),[x,y,z]=q.slice(1).map((v,k)=>v+(r[k+1]-v)*f);
    const dx=r[1]-q[1],dz=r[3]-q[3],walking=Math.hypot(dx,dz)>.01,yaw=walking?Math.atan2(dx,dz):-Math.PI/2,c=Math.cos(yaw),sn=Math.sin(yaw);
    const matrix=[c,0,-sn,0,0,1,0,0,sn,0,c,0,x,y,z,1];
    gl.uniformMatrix4fv(u('model_matrix'),false,matrix);gl.uniformMatrix4fv(u('mvp'),false,multiply(camera,matrix));gl.uniform1i(u('layered'),1);
    const {clip,pose}=motions[walking?'walk':'idle'],phase=frame/spec.native_fps*clip.samples_per_second%(clip.sample_count-1),ix=Math.floor(phase),mix=phase-ix,stride=vertexCount*6;
    for(const p of parts){
      for(let j=0;j<p.n;j++){const v=j*14,k=(p.offset+j)*6,first=ix*stride+k,second=first+stride;for(let c=0;c<3;c++){p.vertices[v+c]=pose[first+c]*(1-mix)+pose[second+c]*mix;p.vertices[v+11+c]=pose[first+3+c]*(1-mix)+pose[second+3+c]*mix}}
      gl.bindBuffer(gl.ARRAY_BUFFER,p.vb);gl.bufferSubData(gl.ARRAY_BUFFER,0,p.vertices);state(p);
      bindTexture(gl.TEXTURE0,local.get(p.texture),p);bindTexture(gl.TEXTURE1,local.get(p.texture2),p);gl.bindVertexArray(p.vao);gl.drawElements(gl.TRIANGLES,p.index_count,gl.UNSIGNED_INT,0);
    }
    return {source:'npc1155',position:[x,y,z],yaw,gait:walking?'walk':'idle'};
  }
  const opaque=draws.filter(d=>!d.blend),blended=draws.filter(d=>d.blend);
  function drawStatic(list){
    gl.uniformMatrix4fv(u('model_matrix'),false,identity);gl.uniformMatrix4fv(u('mvp'),false,camera);gl.uniform1i(u('layered'),0);
    for(const d of list){state(d);bindTexture(gl.TEXTURE0,textures.get(d.texture),d);gl.bindVertexArray(d.vao);gl.drawElements(gl.TRIANGLES,d.index_count,gl.UNSIGNED_INT,0);}
  }
  function render(frame){
    gl.depthMask(true);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);drawStatic(opaque);
    const active=drawActor(frame);drawStatic(blended);gl.depthMask(true);gl.disable(gl.BLEND);if(gl.getError()!==gl.NO_ERROR)throw Error('Title scene WebGL draw failed');return active;
  }
  render(1);gl.finish();
  canvas.style.background='linear-gradient('+a.sky_gradient.join(',')+')';
  const logo=await createImageBitmap(new Blob([read(a.logo)],{type:'image/png'}));if(logo.width!==400||logo.height!==240)throw Error('Title artwork extent mismatch');
  const overlay=document.getElementById('titleLogo').getContext('2d');overlay.imageSmoothingEnabled=false;
  // One screen: retain original logo/copyright pixels, but resize only the logo
  // body to give the source menu button its own clear row over the live plaza.
  overlay.drawImage(logo,0,0,400,216,30,0,340,184);
  overlay.drawImage(logo,0,216,400,24,0,216,400,24);logo.close();
  const label=document.getElementById('titleLabel').getContext('2d'),button=document.getElementById('titleStart');
  if(!a.menu_button)throw Error('Original main menu button asset required');
  const normalButton=await createImageBitmap(new Blob([read(a.menu_button.source_artwork.normal)],{type:'image/png'})),highlightButton=await createImageBitmap(new Blob([read(a.menu_button.source_artwork.highlight)],{type:'image/png'}));
  for(const art of [normalButton,highlightButton])if(art.width!==256||art.height!==64)throw Error('Original menu button extent mismatch');
  function drawButton(selected=false){
    label.imageSmoothingEnabled=false;label.clearRect(0,0,256,64);label.drawImage(selected?highlightButton:normalButton,0,0);
    label.save();label.scale(2,2);const txt='Get the Patch';label.fillStyle='#fff';const width=glyphLine(label,txt,0,100,128);const x=Math.floor((128-width)/2),y=8;
    // Source main menu labels use dark blue glyphs edged with white at the native scale.
    for(const [dx,dy] of [[-1,0],[1,0],[0,-1],[0,1],[-1,-1],[-1,1],[1,-1],[1,1]])glyphLine(label,txt,x+dx,y+dy,124);
    label.fillStyle=selected?'#367eac':'#07588e';glyphLine(label,txt,x,y,124);label.restore();
  }
  const onButton=()=>drawButton(true),offButton=()=>drawButton(false);
  button.addEventListener('pointerenter',onButton);button.addEventListener('pointerleave',offButton);button.addEventListener('focus',onButton);button.addEventListener('blur',offButton);drawButton();
  let titleAudio=null,audioUrl=null;
  if(a.audio){
    audioUrl=URL.createObjectURL(new Blob([read(a.audio)],{type:a.audio.mime}));titleAudio=new Audio(audioUrl);titleAudio.preload='auto';
    // Browsers can disallow sound until user interaction. Never bypass that
    // policy or invent additional gameplay. The original source excerpt is
    // finite until a native loop boundary is established.
    titleAudio.muted=new URLSearchParams(location.search).has('mute');
  }
  const startSound=()=>{if(titleAudio&&titleAudio.paused&&!titleAudio.ended)titleAudio.play().catch(()=>{});};
  const activateAudio=e=>{if(!button.contains(e.target))startSound();};
  window.addEventListener('pointerdown',activateAudio);window.addEventListener('keydown',activateAudio);startSound();
  let active=true,requested=null,prior=-1,raf=0;const began=performance.now();
  window.previewTitle={draws:draws.length,camera:a.source_camera.camera_pose_row,source:'g4',ready:true,nativeFrame:1,actorSource:actor?'npc1155':null,audioSource:a.audio?{duration:a.audio.source_duration_seconds,sha256:a.audio.sha256}:null,audioElement:titleAudio,actor:null,setNativeFrame:frame=>{if(!Number.isFinite(frame)||frame<1||frame>3600)throw Error('Invalid native frame');requested=frame;window.previewTitle.actor=render(frame);window.previewTitle.nativeFrame=frame}};
  function tick(t){if(!active)return;const frame=requested===null?1+Math.floor((t-began)*.06)%3600:requested;if(requested===null&&actor&&(prior<0||frame<prior||frame-prior>=2)){const had=window.previewTitle.actor!==null;const potentiallyVisible=frame>=1200&&frame<=3120;if(potentiallyVisible||had)window.previewTitle.actor=render(frame);window.previewTitle.nativeFrame=frame;prior=frame}raf=requestAnimationFrame(tick);}
  if(actor)raf=requestAnimationFrame(tick);
  return ()=>{active=false;cancelAnimationFrame(raf);button.removeEventListener('pointerenter',onButton);button.removeEventListener('pointerleave',offButton);button.removeEventListener('focus',onButton);button.removeEventListener('blur',offButton);normalButton.close();highlightButton.close();window.removeEventListener('pointerdown',activateAudio);window.removeEventListener('keydown',activateAudio);if(titleAudio){titleAudio.pause();titleAudio.removeAttribute('src');titleAudio.load();URL.revokeObjectURL(audioUrl)}for(const {vao,vb,ib} of resources){gl.deleteVertexArray(vao);gl.deleteBuffer(vb);gl.deleteBuffer(ib)}for(const t of textures.values())gl.deleteTexture(t);gl.deleteProgram(program);window.previewTitle.ready=false};
};

