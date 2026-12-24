# G4 title source verification

The local source state G4_Runtime_8c19dc8383634628b7200c37de449c19.state has SHA-256 6494a0b6877fa0941a92ac86fae6fbe94a520e82fc5c022ae1c2d6645997c3fb.  The exact original title inverse view is resident at offset 148164348, with the matching inverse at offset 148164300 and a byte-identical camera pose at 161407860. The native camera is at (76, 4.7, 32), with a vertical field of view of 25 degrees. The native 3DS projection values (2.7064, 4.5107) and aspect ratio are preserved in WebGL's equivalent unrotated projection. The mall transform at (75.5, 3, 6.5) repeats at offsets 146598548, 147957948 and 147958236. Both native item grids agree on the plaza placements. Original source models and textures are used for the mall, trees, lamps, pillar, and actual ground blocks.

The seven authored camera-track endpoints were first inspected and found not to match the settled mall camera. The original view/inverse pair, source projection and repeated mall transform supersede the earlier camera fit. Exact native object placements replace visual fitting. The floor is source geometry, not a screenshot. Source object brightness is calibrated to the native reference; the native star animation and exact lighting pipeline are not fully reconstructed. No additional image art, music, or dialogue is invented.

## Local preparation

The scripts require the user's original local extraction and native state; no original assets are committed.

- probe_g4_title_camera.py, probe_g4_title_map.py and existing title source witness diagnostics
- fit_g4_title_mall_camera.py and package_g4_title_mall_inspection.py (initial source geometry extraction; the earlier camera placement is replaced below)
- package_g4_title_terrain_inspection.py (all 56 source area0 blocks)
- probe_g4_title_native_camera.py (exact static view, inverse, projection, grid)
- package_g4_title_plaza_inspection.py (resident camera and source plaza objects)
- package_g4_title_runtime.py (conservative frustum exclusion, local source artwork and renderer shader inputs)
- pack_runtime_scenes.py --output public/play-preview/packs
- Copy client preview.html to index.html and the client JavaScript files into public/play-preview.
- title_runtime_smoke.py tests the native-size, desktop and mobile route with audio muted.

The real title route loads only boot and title, then adds opening on the Get the Patch action without starting the town or an enrollment/account. On the native 400-by-240 upper screen, the mean absolute RGB difference over the final 44 floor rows is 4.88 against the original title reference. Static geometry visual inspection shows the native mall, tree silhouettes, lamps, pillar and tiling in the correct perspective. The title group is 580,444 compressed bytes (3,430,468 decoded bytes); boot and field remain byte-identical to the earlier build. The complete runtime asset packs total 28,907,992 compressed bytes.

All three title-to-Sol browser journeys passed without page or console errors. The gameplay and final title remain incomplete: there is no live title music, the dynamic NPCs and native star effects are pending, and enrollment/guestbook/quest dialogue awaits approval. No public deployment.
