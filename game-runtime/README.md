# Playable archive runtime (development)

This branch is intentionally not deployed. Its local preview uses the source-bound C++ renderer and movement/collision/route implementation from the existing Tongari Boushi Online project. The multiplayer transport is removed and the same core runs within WebAssembly. The local title preview uses the original source logo and 3DS plaza; no invented logo is included.

## Prepare, build, test
1. On the original development computer, run Python 3.11 with Pillow and the existing original-game research parsers:
   python game-runtime/research/prepare_assets.py "C:\Users\darke\Documents\repos\Tongari Boushi Online"
2. Prepare the original local opening room, camera and seated actor (separate from the town assets):
   python game-runtime/research/package_g4_opening_runtime.py "C:\Users\darke\Documents\repos\Tongari Boushi Online"
   Optional creator development assets: run package_g4_enrollment_ui.py, capture_g4_creator_options.py, render_g4_creator_lower.py, verify_g4_creator_options.py, package_g4_creator_ui.py, and package_g4_creator_appearance.py (after package_g4_player.py --creator-hair for each verified option; see research/g4-enrollment-source-review.md). For the female variant, run capture_g4_creator_female.py, capture_g4_creator_options.py --female, render_g4_creator_lower.py --female, verify_g4_creator_options.py --female, package_g4_player.py --female-body, and package_g4_creator_appearance.py --female, then package_g4_creator_ui.py with both option maps. The local ?creator and ?creator&female routes exercise the actual respective creator controls and 3D avatar; projection fitting uses SciPy/OpenCV and native screenshot evidence. Run creator_ui_smoke.py and creator_ui_smoke.py --female. The female appearance package excludes duplicate default hair and shares palette textures only in the creator UI pack. No account, approved dialogue, or final enrollment flow is connected.
   For the local title route, see the source witnesses in research/g4-title-source-review.md. Run probe_g4_title_native_camera.py after the original title state and terrain inspections; regenerate package_g4_title_plaza_inspection.py and package_g4_title_runtime.py. Run title_runtime_smoke.py after building packs. The original title camera and object placements are recovered. Dynamic characters, exact star effects, audio and final enrollment dialogue remain pending.
   Build and verify lossless, content-addressed scene packs:
   python game-runtime/research/pack_runtime_scenes.py --output public/play-preview/packs
3. Use the existing pinned Emscripten SDK 6.0.12 (SDL3 3.4.18). From WSL:
   source /root/.cache/tbo-tools/emsdk/emsdk_env.sh
   emcmake cmake -S game-runtime -B /root/.cache/tbo-tools/playable-archive-build -G Ninja -DCMAKE_BUILD_TYPE=Release
   cmake --build /root/.cache/tbo-tools/playable-archive-build --parallel 4
4. Copy game-runtime/src/client/preview.html as public/play-preview/index.html; copy preview.js, creator.js, creator-avatar.js and title.js to public/play-preview/.
5. python game-runtime/tests/browser_smoke.py starts a loopback-only server, verifies original-world walking, greeting with authentic window/source font, movement freeze, a real doorway/field transition, absence of multiplayer requests, and no browser errors.
6. Run scene_pack_smoke.py to check cold load, slow connection pause and cached return, and scene_pack_coverage.py (with the local server running) for technical coverage of all scene packs.
7. For manual local testing, from public/play-preview: python -m http.server 8737 --bind 127.0.0.1. Navigate to http://127.0.0.1:8737 on this PC. The title-to-opening path at http://127.0.0.1:8737/?title has a single Get the Patch action that enters the actual Sol renderer without starting a town character. The local pre-release entry at http://127.0.0.1:8737/?opening loads the actual opening renderer and runs its native camera and Sol motion. It is not the finished title or enrollment flow; the temporary Continue button returns to the existing town preview. Run opening_runtime_smoke.py for native, desktop, and touch viewport playback. The opening pack is loaded separately and never forced on the standard town preview.

The converted original assets and compressed scene packs remain local and ignored. The former monolithic game.data is no longer required; see research/scene-pack-review.md. Do not deploy a preview or commit game assets without an approved publishing plan. The original online project and live archive main branch remain untouched. All game content remains the respective rights holder's property.

## Next implementation gates
- Capture actual title screen and Room of Beginning and Ending from original title flow, validate Sol actor and dialogue assets and character creator including singing voices, and prepare source-bound browser scenes. Do not use invented placeholder art.
- Fix original-world camera/door/render issues visually against direct DS/3DS captures. Add scripted NPC roster and source-linked real dialogue, then actual original minigame adaptations.
- Implement account and quest completion server-side with isolated backend before changing download access or production website.
