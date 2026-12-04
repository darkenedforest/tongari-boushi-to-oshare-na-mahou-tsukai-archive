# Original DS sound catalog

Run from the archive checkout with Python 3.11, NumPy, Numba, SoundFile, ndspy, and a C++17 toolchain. On Windows the builder also recognizes Visual Studio C++ Build Tools. Use a clean Japanese Rev 1 ROM and an empty scratch directory with at least 1 GiB available.

```text
python scripts/build_original_ds_audio.py original.nds scratch/audio --publish --index public/data/original-audio.json
```

The builder verifies the cartridge and SDAT hashes, renders previews, checks every original byte range against the cartridge, and checks public CORS, HTTP 206 and content hashes before installing the root catalog. The scratch directory holds build intermediates and can be removed after the published checks finish. The large source ROM is never placed in a public pack.

Every populated INFO slot has its own catalog ID. Sequence entries link to their sound bank and player. Banks include native instrument programs and wave references. Embedded SWAV downloads contain the exact sample record from the SWAR, including its native info header. The lossless mono preview plays one pass and preserves the source sample rate. The record includes its loop settings.

Sequence auditions are stereo Vorbis previews synthesized with the original SSEQ, SBNK and SWAR data and native sequence volume. Music and general sequences play up to 24 seconds. Sound effects and voice sequences play up to 12 seconds. Muted sequences retain their original downloads. The main sound archive contains no streamed STRM or SSAR entries.

The generator pins its playback engine to a source revision and applies the DS signed-predictor and ADPCM-length corrections at build time. [SSEQPlayer source](https://github.com/kode54/SSEQPlayer/tree/77222d3657adff358fb4e610d3e56bb7ada8ec24)

## Nintendo Wi-Fi setup utility

```text
python scripts/build_original_wifi_audio.py original.nds scratch/wifi-audio --publish --index public/data/original-wifi-audio.json
```

The utility keeps its sound archive in compressed member 393, `dwc/utility.bin!/sound/sound_data.sdat.l`. Its 23 cue selectors share one original SSAR event stream. Previews begin at each cue's native offset with its recorded volume and bank. The native download for each cue is the complete shared SSAR, which preserves branch and call targets. Per-cue metadata also identifies the original 12-byte descriptor. The utility has no symbol table, so labels use the native cue and sample numbers.
