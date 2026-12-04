# Original DS model, texture and motion catalog

The public index is `public/data/original-media.json`. Its pages identify each asset by its cartridge filename and complete nested member path. Models in the same Nitro dictionary have separate model indices. A shared payload still has a row at each of its original locations.

## Rebuild

Use the Japanese Rev 1 game with SHA-256 `f23309b01a333c97fd6da0af64ddc1190f9c61e0d6b4ac2ec5460d59103c9386`. The builder uses the existing v2 model-export index from the sibling translation checkout to recognize model views. Decompressed cartridge bytes are authoritative.

```text
python scripts/build_3d_assets.py --rom original.nds
python scripts/build_original_media.py original.nds <scratch-directory>
python scripts/verify_original_media.py original.nds <scratch-directory>
```

The full established viewer rebuild reapplies `restore_original_model_motion.restore_archive` after its material corrections. It uses `3d-pose-previews.json`, original rigid joint-local vertices and verified motion ranges. Rebuilding a missing legacy thumbnail requires Chrome and Python Playwright.

Pass `--publish` to `build_original_media.py` to verify the build, upload immutable media and gzip JSON pages, and then write the two public entry points. A working Google Cloud login with object creation and read access to the archive bucket is required for that step. Remove the scratch packs and pages after checking the public downloads. The website build itself consumes the small public indexes.

## Media and previews

The `original` reference holds the byte offset, length, filename and SHA-256 of the full native member. A texture inside a model, a named model in a multi-model file, or a clip inside a motion bank points to its original parent file. PNG thumbnails and GLB meshes or motion tracks have separate references. A single HTTP byte range retrieves an individual resource from a content-addressed pack.

An original-material correction uses native item or resident-family banks. Other runtime-swappable materials can have several original appearances. Their initial viewer image uses a retail texture selection, and the texture library exposes alternatives. The source of each corrected default is listed in `public/data/3d-binding-corrections.json`. The 3D viewer can also show a separately labeled original motion frame or local shape when an unanimated model has no visible rest pose. Multi-model banks use the same original local-coordinate correction for newly exported meshes.

Skeletal previews use matching player motion sets, or an original companion model in the same source group with compatible joint indices. Visibility previews show the original per-frame node bits. Material/color, texture-transform and texture-pattern resources retain their native downloads. The catalog distinguishes components, genuinely transparent originals, and available views.

`public/data/original-media-coverage.json` accounts for every named cartridge file and identifies its media, scene data, separate 2D/audio resources, event scripts, text or other data. The media packs contain individual resource payloads. Game programs and the cartridge image are excluded.
