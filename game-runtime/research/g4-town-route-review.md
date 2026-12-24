# G4 town keyboard route review — 2026-12-24

Technical preview at b087b7b2. This is real headless Chromium keyboard input, muted, not direct scene injection: tracing the checkpoint is observational only. The waypoints are test aids, not the player navigation design. Run `python game-runtime/tests/recorded_town_route.py` with preview listening on port 8737.

## Results
- Second recorded attempt completed. Dorm scene 14 → exterior 1000 (~6 s), descending and ascending actual staircases → magic shop scene 51 at 55.42 s → exterior at 55.98 s → school scene 6 at 78.72 s. No page errors. School arrival world position (44.7073, 3.6, 24.8982).
- First attempt reached the school but failed to invoke the entrance: the input position at z25.58 was beyond the 1.5-unit interaction range of the z24 boundary. A closer ordinary keyboard approach passed on second attempt; no production collision or travel code was changed.
- Recording page@ecea4aef542ebc1f4900bf221c3aaf13.webm and town-route-latest.json are local QA outputs (not shipped). Reviewed all ten sequential 2fps contact sheets plus full-sized school door / arrival screenshots. This is sampled visual inspection, not a full-resolution frame-by-frame review.

## Visual findings
- Exterior dorm transition and animated door are readable; walking and the two stair crossings remain continuous, character stays above the terrain. No large cyan ground gaps seen along this route. Town geometry/pavement and shop routes are recognizable.
- Early NPC crossing: player and an NPC overlap briefly around the first staircase approach. Other NPC interactions and avoidance still need work.
- Building/decoration occlusion near the candy fence and shop plaza produces abrupt disappearing geometry; the clocked route shows partial transparent building surfaces for visibility. Some small path seams and a very thin stray line near shop plaza. Not all fades look natural.
- Magic shop is reached correctly, but entry/exit is abrupt compared with dorm animation; shop interior staff stands behind counter, actual quest handling not implemented. The player is still a placeholder, not approved stock appearance.
- School facade has a conspicuous dark rectangular ground band ending straight across the orange terrain; black entrance aperture, exposed red threshold and partly submerged stepping stones. Bench edges appear awkward at the band. Entering works, but this needs native model/terrain registration review rather than declaring visual acceptance. School interior arrival shows threshold rug, black surroundings and camera framing on a largely empty floor; natural entry framing/transition and source-faithful room population remain unverified.
- This is not a full gameplay acceptance: no signed guestbook, actual dialogue, grind, skill challenges, chalkboard sequence, or patch entitlement implemented here. The latest proposed script awaits approval. No public site release.
