# Playable archive runtime (development)

This branch is intentionally not deployed. Its local preview uses the source-bound C++ renderer and movement/collision/route implementation from the existing Tongari Boushi Online project. The multiplayer transport is removed and the same core runs within WebAssembly. No custom title/logo is included.

## Prepare, build, test
1. On the original development computer, run Python 3.11 with Pillow and the existing original-game research parsers:
   python game-runtime/research/prepare_assets.py "C:\Users\darke\Documents\repos\Tongari Boushi Online"
2. Use the existing pinned Emscripten SDK 6.0.12 (SDL3 3.4.18). From WSL:
   source /root/.cache/tbo-tools/emsdk/emsdk_env.sh
   emcmake cmake -S game-runtime -B /root/.cache/tbo-tools/playable-archive-build -G Ninja -DCMAKE_BUILD_TYPE=Release
   cmake --build /root/.cache/tbo-tools/playable-archive-build --parallel 4
3. Copy src/client/preview.html as public/play-preview/index.html and preview.js to public/play-preview/preview.js.
4. python game-runtime/tests/browser_smoke.py starts a loopback-only server, verifies original-world walking, greeting with authentic window/source font, movement freeze, a real doorway/field transition, absence of multiplayer requests, and no browser errors.
5. For manual local testing, from public/play-preview: python -m http.server 8737 --bind 127.0.0.1. Navigate to http://127.0.0.1:8737 on this PC.

The converted source assets and 72 MB generated data archive remain local and ignored. Do not deploy a preview or commit game assets without an approved publishing plan. The original online project and live archive main branch remain untouched. All game content remains the respective rights holder's property.

## Next implementation gates
- Capture actual title screen and Room of Beginning and Ending from original title flow, validate Sol actor and dialogue assets and character creator including singing voices, and prepare source-bound browser scenes. Do not use invented placeholder art.
- Fix original-world camera/door/render issues visually against direct DS/3DS captures. Add scripted NPC roster and source-linked real dialogue, then actual original minigame adaptations.
- Implement account and quest completion server-side with isolated backend before changing download access or production website.
