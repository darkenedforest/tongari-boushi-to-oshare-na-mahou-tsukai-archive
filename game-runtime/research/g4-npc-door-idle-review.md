# G4 staff idle and dormitory entrance visual review — 2026-12-24

## Source and implementation

- Uses the original 3DS character motion archive candidate 001 (28 frames, 29 endpoint-inclusive samples). All 12 original staff meshes have the matching 25-bone skeleton and 19 named motion tracks. Relative bind-pose retargeting retains each character's own mesh proportions, rather than applying the player bind transforms as absolute NPC transforms. Native runtime selection and timing for individual staff are not yet traced; 30 FPS is a preview adaptation.
- Staff now have independent position/normal sample metadata and interpolation; original player gait remains independent. Original art is not replaced or regenerated.
- The original dormitory door's lit backing is not part of the closed door. The exact native backing mesh no longer writes depth or renders at the closed motion endpoints; the door and its original texture are unchanged.

## Actual muted playtest

Reviewed 22.6 seconds of actual local browser recording at 4 sampled frames per second, including dialogue, walking, exit, outdoor walking, re-entry and return. Reginald remains visually behind the reception desk with a less rigid idle; the exterior closed door no longer glows through the panel, and the open-door animation retains the illuminated opening. Dialogue remains the original source greeting (quest dialogue pending approval), with text contained within the bubble. The camera and doorway transition are visible in the actual recording, not a mockup.

Desktop browser smoke (movement, dialogue blocked movement, actual exit, no multiplayer calls, no browser errors), mobile landscape and mobile portrait (tap dialogue, close, bubble fits): passed. The source assets and build have not been published to the public archive.

Remaining visual work: validate actor motion against native NPC runtime, add original-style contact shadows, inspect occlusion/fading of scene fixtures and active camera on longer traversal, add resident routes and interaction staging. This is a preview milestone, not full game acceptance.
