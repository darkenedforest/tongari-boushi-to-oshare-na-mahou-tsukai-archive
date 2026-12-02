/* Uses the same VCDIFF decoder as the archive's existing release patcher. */

importScripts('../3ds-luma/luma.js', '../rom-patcher-js/modules/BinFile.js', '../rom-patcher-js/modules/HashCalculator.js',

              '../rom-patcher-js/modules/RomPatcher.format.vcdiff.js');

const hash = async bytes => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), x => x.toString(16).padStart(2,'0')).join('');

self.onmessage = async ({data}) => {

  try {

    const {file, source, recipe} = data;

    if (data.game !== 'ds' && file.size !== source.size) throw Error('Choose the original Japanese 3DS cartridge dump.');

    let rom = new Uint8Array(await file.arrayBuffer());

    postMessage({status:'Checking the Japanese ROM…'});

    if (data.game !== 'ds' && await hash(rom) !== source.sha256) throw Error('This ROM does not match the supported Japanese cartridge.');

    async function apply(input, step) {

      postMessage({status:'Downloading patch data…'});

      let url = new URL(step.file, self.location.href);

      // The public GCS media endpoint also supports local site previews.

      if (url.origin === 'https://storage.googleapis.com' && url.pathname.startsWith('/media-library-119506-public/')) {

        const object=url.pathname.slice('/media-library-119506-public/'.length);

        url=new URL('https://storage.googleapis.com/download/storage/v1/b/media-library-119506-public/o/'+encodeURIComponent(object)+'?alt=media');

      }

      const response = await fetch(url);

      if (!response.ok) throw Error('Patch download failed (' + response.status + ').');

      const patch = new Uint8Array(await response.arrayBuffer());

      if (await hash(patch) !== step.sha256) throw Error('Patch checksum mismatch.');

      postMessage({status:'Rebuilding and verifying game data…'});

      const output = new VCDIFF(new BinFile(patch)).apply(new BinFile(input), !step.result)._u8array;

      if (step.result && await hash(output) !== step.result) throw Error('The rebuilt ROM failed verification.');

      return output;

    }

    if (data.game === 'ds') {
      const md5=HashCalculator.md5(rom.buffer);
      const revision=data.release.revisions.find(r=>r.md5.toLowerCase()===md5);
      if (!revision) throw Error('Choose a clean Japanese DS ROM (Rev 0 or Rev 1).');
      postMessage({status:'Applying the English patch for '+revision.label+'…'});
      const result=await apply(rom,{...revision,result:data.release.result});
      postMessage({rom:result.buffer},[result.buffer]);return;
    }
    if (recipe.composition) {

      const {size,ranges}=recipe.composition;

      const result=new Uint8Array(size);

      for (const [id,spans] of Object.entries(ranges)) {

        const input=id==='base' ? rom : await apply(rom,data.upstream[id]);

        for (const [from,to,length] of spans) {

          if (from<0 || to<0 || length<=0 || from+length>input.length || to+length>size) throw Error('Invalid resource range in build catalog.');

          result.set(input.subarray(from,from+length),to);

        }

      }

      rom=result;

    }

    for(const step of recipe.steps) rom=await apply(rom,step);

    if(data.target==='luma'){
      postMessage({status:'Preparing the Luma3DS folder…'});
      const input=new Uint8Array(await file.arrayBuffer());
      const parts=TongariLuma.buildCustom(input,rom);
      postMessage({archive:new Blob(parts,{type:'application/zip'})});
    }else postMessage({rom:rom.buffer}, [rom.buffer]);

  } catch (e) {

    postMessage({error:e.message});

  }

};
