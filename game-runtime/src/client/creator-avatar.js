/* Source-native creator actor presentation. It reuses the existing player's G4
   position/UV/color/normal layout, source skin/cloth layer equation and baked
   gait samples; the separate transparent canvas leaves the town renderer alone.
   Camera is calibrated against native creator bounds, not a traced controller. */
window.createCreatorAvatar=function(Module,canvas,female=false){
  const gl=canvas.getContext('webgl2',{alpha:true,premultipliedAlpha:false,antialias:false,preserveDrawingBuffer:true});
  if(!gl)throw Error('WebGL2 needed for creator');
  const read=ref=>Module.FS.readFile('/'+(typeof ref==='string'?ref:ref.path));
  const json=ref=>JSON.parse(new TextDecoder('utf8',{fatal:true}).decode(read(ref)));
  const manifest=json(female?'assets/creator/female-appearance.json':'assets/creator/appearance.json'),base=json(female?manifest.body:'assets/characters/player/player.json');
  if(manifest.schema!==1||manifest.body_scale!==base.source_world_scale)throw Error('Creator appearance manifest invalid');
  function shader(type,source){
    const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;
  }
  const vs=shader(gl.VERTEX_SHADER,`#version 300 es
precision highp float;
layout(location=0) in vec3 pos;layout(location=1) in vec2 uv;
layout(location=2) in vec4 color;layout(location=3) in vec2 uv2;
layout(location=4) in vec3 normal;
uniform float yaw;uniform vec4 projection;uniform vec2 center;out vec2 a;out vec2 b;out vec4 tint;
void main(){float c=cos(yaw+projection.w),s=sin(yaw+projection.w);vec3 p=vec3(c*pos.x+s*pos.z,pos.y-1.,-s*pos.x+c*pos.z);float cp=cos(projection.y),sp=sin(projection.y);p=vec3(p.x,cp*p.y-sp*p.z,sp*p.y+cp*p.z);float w=1.-projection.z*p.z;a=uv;b=uv2;tint=color;gl_Position=vec4((center.x/200.-1.)*w+p.x*projection.x/200.,(1.-center.y/120.)*w+p.y*projection.x/120.,-p.z*.25,w);}`);
  const fs=shader(gl.FRAGMENT_SHADER,`#version 300 es
precision highp float;in vec2 a;in vec2 b;in vec4 tint;
uniform sampler2D primary;uniform sampler2D secondary;out vec4 result;
void main(){vec4 f=texture(primary,a),skin=texture(secondary,b);vec4 mixed=vec4(mix(skin.rgb,f.rgb,f.a),min(1.,skin.a+f.a));result=mixed*tint;if(result.a<.5)discard;}`);
  const program=gl.createProgram();gl.attachShader(program,vs);gl.attachShader(program,fs);gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));gl.deleteShader(vs);gl.deleteShader(fs);
  gl.useProgram(program);gl.uniform1i(gl.getUniformLocation(program,'primary'),0);gl.uniform1i(gl.getUniformLocation(program,'secondary'),1);
  const yawLocation=gl.getUniformLocation(program,'yaw'),camera=manifest.projection;
  if(!camera||camera.fit_iou<(female?.91:.93))throw Error('Missing source creator projection calibration');
  gl.uniform4f(gl.getUniformLocation(program,'projection'),camera.scale,camera.pitch,camera.inverse_distance,camera.yaw);
  gl.uniform2f(gl.getUniformLocation(program,'center'),camera.cx,camera.cy);
  function texture(w,h,data){
    if(data.length!==w*h*4)throw Error('Creator texture mismatch');
    const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,data);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);return t;
  }
  const cloth=texture(base.textures.cloth.width,base.textures.cloth.height,read(base.textures.cloth));
  const face=texture(64,64,read(base.textures.face)),skin=texture(64,64,read(base.textures.skin));
  function updateTexture(t,w,h,data){if(data.length!==w*h*4)throw Error('Invalid appearance texture');gl.bindTexture(gl.TEXTURE_2D,t);gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,data);}
  function meshSet(meta,skipHair){
    const data=read(meta.geometry),raw=read(meta.motion),motion=meta.motion,clip=motion.clips.idle;
    if(motion.components_per_vertex!==6||clip.new_runtime_samples_per_second!==60||clip.sample_count!==57||clip.loop_samples!==56)throw Error('Unexpected source gait');
    const start=clip.offset_bytes,end=start+clip.sample_count*motion.sample_stride_bytes,pose=new Float32Array(raw.slice(start,end).buffer);
    const parts=[];let offset=0;
    for(const draw of meta.draws){
      const n=draw.vertex_count,vertexOffset=offset;offset+=n;
      if(skipHair&&draw.mesh.startsWith('hair_'))continue;
      if(draw.vertex_stride!==14||draw.index_count%3||draw.vertex_offset+n*56>data.length||draw.index_offset+draw.index_count*4>data.length)throw Error('Invalid source mesh');
      const vertices=new Float32Array(data.slice(draw.vertex_offset,draw.vertex_offset+n*56).buffer);
      const indices=new Uint32Array(data.slice(draw.index_offset,draw.index_offset+draw.index_count*4).buffer);
      const vao=gl.createVertexArray(),vbo=gl.createBuffer(),ibo=gl.createBuffer();
      gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,vbo);gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.DYNAMIC_DRAW);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ibo);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indices,gl.STATIC_DRAW);
      [[0,3,0],[1,2,3],[2,4,5],[3,2,9],[4,3,11]].forEach(([i,n,o])=>{gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,gl.FLOAT,false,56,o*4);});
      parts.push({vao,vbo,ibo,vertices,n,vertexOffset,count:indices.length,primary:draw.texture==='face'?face:cloth});
    }
    if(offset!==motion.vertex_count||pose.length!==57*offset*6)throw Error('Creator motion mismatch');
    return {parts,pose,stride:offset*6};
  }
  const body=meshSet(base,true),hairSets=new Map();
  let activeHair=null,activeSource=null,yaw=0,running=true,frameCount=0;
  function select(source){
    if(!manifest.hair[source.hair]||!manifest.textures.face[source.face]||!manifest.textures.skin[source.skin]||!manifest.textures.haircolor[source.haircolor])throw Error('Creator source option invalid');
    if(!hairSets.has(source.hair))hairSets.set(source.hair,meshSet(json(manifest.hair[source.hair]),false));
    activeHair=hairSets.get(source.hair);
    if(!activeSource||activeSource.face!==source.face)updateTexture(face,64,64,read(manifest.textures.face[source.face]));
    if(!activeSource||activeSource.skin!==source.skin||activeSource.haircolor!==source.haircolor){
      const data=new Uint8Array(read(manifest.textures.skin[source.skin])),hair=read(manifest.textures.haircolor[source.haircolor]);
      for(let row=0;row<32;row++)data.set(hair.subarray(row*128,(row+1)*128),((row+32)*64+32)*4);
      updateTexture(skin,64,64,data);
    }
    activeSource={...source};
  }
  function drawSet(set,phase){
    const i=Math.floor(phase),f=phase-i,start=i*set.stride,next=(i+1)*set.stride;
    for(const p of set.parts){
      for(let j=0;j<p.n;j++){
        const k=(p.vertexOffset+j)*6,v=j*14;
        for(let n=0;n<3;n++){p.vertices[v+n]=set.pose[start+k+n]*(1-f)+set.pose[next+k+n]*f;p.vertices[v+11+n]=set.pose[start+k+3+n]*(1-f)+set.pose[next+k+3+n]*f;}
      }
      gl.bindBuffer(gl.ARRAY_BUFFER,p.vbo);gl.bufferSubData(gl.ARRAY_BUFFER,0,p.vertices);
      gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,p.primary);gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,skin);
      gl.bindVertexArray(p.vao);gl.drawElements(gl.TRIANGLES,p.count,gl.UNSIGNED_INT,0);
    }
  }
  const began=performance.now();
  function frame(t){
    if(!running)return;
    gl.viewport(0,0,400,240);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LESS);gl.disable(gl.CULL_FACE);gl.disable(gl.BLEND);
    gl.useProgram(program);gl.uniform1f(yawLocation,yaw);
    if(activeHair){const phase=(camera.pose_sample+(t-began)*.06)%56;drawSet(body,phase);drawSet(activeHair,phase);window.previewCreatorAvatar={frame:++frameCount,yaw,source:{...activeSource}};}
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  return {select,rotate:delta=>yaw=(yaw+delta)%(Math.PI*2),stop:()=>{running=false}};
};
