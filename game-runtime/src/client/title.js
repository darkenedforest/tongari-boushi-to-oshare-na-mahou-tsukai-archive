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
  gl.depthMask(true);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.uniformMatrix4fv(u('mvp'),false,a.camera_mvp_matrices[0]);const wrap=n=>n===0?gl.CLAMP_TO_EDGE:n===3?gl.MIRRORED_REPEAT:gl.REPEAT;
  for(const d of [...draws.filter(d=>!d.blend),...draws.filter(d=>d.blend)]){
    if(d.blend){gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false)}else{gl.disable(gl.BLEND);gl.depthMask(true)}
    if(d.cull==='BackFace'){gl.enable(gl.CULL_FACE);gl.cullFace(gl.BACK)}else gl.disable(gl.CULL_FACE);
    gl.uniform1f(u('alpha_cutoff'),d.alpha_test_raw[0]&1?.5:0);gl.uniform1i(u('layered'),0);gl.uniform1i(u('source_unlit'),d.source_unlit?1:0);
    gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,textures.get(d.texture));gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,wrap(d.wrap_u));gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,wrap(d.wrap_v));gl.bindVertexArray(d.vao);gl.drawElements(gl.TRIANGLES,d.index_count,gl.UNSIGNED_INT,0);
  }
  gl.depthMask(true);gl.disable(gl.BLEND);gl.finish();if(gl.getError()!==gl.NO_ERROR)throw Error('Title scene WebGL draw failed');
  canvas.style.background='linear-gradient('+a.sky_gradient.join(',')+')';
  const logo=await createImageBitmap(new Blob([read(a.logo)],{type:'image/png'}));if(logo.width!==400||logo.height!==240)throw Error('Title artwork extent mismatch');
  const overlay=document.getElementById('titleLogo').getContext('2d');overlay.imageSmoothingEnabled=false;overlay.drawImage(logo,0,0);logo.close();
  const label=document.getElementById('titleLabel').getContext('2d');label.imageSmoothingEnabled=false;label.fillStyle='#f6f9ff';const width=glyphLine(label,'Get the Patch',0,5,114);label.clearRect(0,0,114,22);glyphLine(label,'Get the Patch',Math.floor((114-width)/2),5,114);
  window.previewTitle={draws:draws.length,camera:a.source_camera.camera_pose_row,source:'g4',ready:true};
  return ()=>{for(const {vao,vb,ib} of resources){gl.deleteVertexArray(vao);gl.deleteBuffer(vb);gl.deleteBuffer(ib)}for(const t of textures.values())gl.deleteTexture(t);gl.deleteProgram(program);window.previewTitle.ready=false};
};

