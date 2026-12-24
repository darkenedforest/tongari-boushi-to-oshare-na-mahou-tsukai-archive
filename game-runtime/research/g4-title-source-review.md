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

## Native roaming title character, 19:37 JST

Original native source state capture over 3,600 frames identified the resident classmates npc1101, npc1124 and npc1155 by the actual loaded model and cloth filenames, not by guessing their identity from colors. The three original G4 model/skin/face/cloth assets were converted with the existing source-bound resident pipeline (`package_g4_residents.py <online> --title`). The title currently loads only npc1155, the red-hatted resident visible in the left foreground in source frame 2400; the other two are not arbitrarily placed.

`trace_g4_title_actors.py <online>` repeats the original isolated 3DS title capture muted and preserves the ROM and source save hashes. It records 31 screenshots and matching native memory witnesses without retaining 31 whole states. Three identical position matrices at relative offsets -495016/-494952/-494904 from the resident npc1101 model filename anchor show the same active actor motion in 21 sampled frames from 1200 to 3600. At frame 2400 the original position is (73.9260788,3.0803223,22.6028996); it projects to the visible left foreground in the precise native title camera. The browser uses the actual sampled sequence, interpolated between samples, plus original 002 walk/001 idle animations retargeted to this actor. Gait timing, precise native bone transforms, heading and exact material lighting are not traced. No random actor route or artificial artwork introduced. At the title restart boundary the actor is offscreen.

Muted headless browser screenshots at frames 1680,2160,2400,2520,3600 verified natural occlusion behind the source title overlay, visible movement across the same foreground locations, and no actor when offscreen. Original native screenshots were compared individually; the retargeted current gait/heading and shading differ slightly from the original. Real title-to-Sol desktop/mobile/native smoke passed without page/console errors. No additional town assets loaded; boot and field asset packs byte-identical. Overall pack total 29,458,027 compressed bytes, an increase of 550,035 for the native actor. The other native actors and star animation remain unimplemented; do not label this a full title recreation. No original source media published.

## Corrected original menu button (19:47 JST)

The user explicitly rejected the temporary plain button and required the actual normal game menu control. The original native menu screenshot G4_Runtime_fa51d76ad5684263a13ae6a6e6c0beea_Step0.png shows the blue enrollment button in the lower screen, with white trim, curling corners and diamond pattern. The source is menu_mainmenu.tarc / mainmenu.arc, main_btn_01.bclyt, main_btn_02.bclim and the corresponding highlight main_btn_03.bclim (256x64). Not the unrelated rounded common-menu oval. package_g4_title_button.py verifies archive/layout SHA and 1.521 original native RGB mean absolute error for opaque unaffected pixels. Only the baked Japanese text area is replaced from the same original 16-pixel repeating diamond motif; the original trim and all other pixels are unchanged. The source bitmap alphabet supplies the English label, outlined like the original. Actual hover/focus highlights use the original lighter button artwork. The browser's button is now native proportion, at the center of lower screen. Native-size/desktop/touch title-to-Sol smoke and source actor regression passed, no browser errors. The packed addition is 4,300 bytes; no changes to boot or field.
