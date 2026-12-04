# Outdoor garden verification

The DS stores the outdoor field as 80 columns and 96 rows. The edit moves an existing flower, mature blackberry bush or berry sapling onto verified empty soil. All five bytes move together. Ordinary roses, tulips, marguerites and May lilies use stored IDs 400–415. The two verified blackberry stages use 324 and 334. Trees, other berry stages, special or wilted flowers, fungi, weeds and Mandrake remain available for inspection.

## Planted artwork

The grid, plant list and drag preview select artwork by the stored plant ID and
its three attribute bytes. In the verified native field, the mature picked
blackberry bush used `berry_af_bla`; its sapling used `berry_nae`. White Tulip
used `hana0_tulip_a`. The atlas contains 68 distinct planted looks for 160
observed combinations across 99 IDs. This includes all 18 species and stages
the editor can move. For a combination without a verified field binding, the
editor uses its original inventory icon where available.

To rebuild the atlas, run `python scripts/build_garden_art.py original.nds`
with the clean Japanese Rev 1 cartridge. The generator reads model names and
submodel indices from `src/data/outdoor_art_bindings.json`, then resolves their
textures and palettes from the cartridge's material records.
It omits geometry the terrain hides underground and frames the remaining plant
on a transparent tile. Use `--evidence output.json` to record the source paths
and materials for each model.

The [native field comparison](<../../../Tongari DS3 Finalization - Review/Engine audit experiments/Garden planted model and color verification.zip>) records the model bindings and original screen renders. The [published editor checks](<../../../Tongari DS3 Finalization - Review/Engine audit experiments/Published native Garden artwork and save verification.zip>) cover desktop and touch rendering as well as export and re-import.

## Saved coordinates

The grid begins at 0x04ac in the independently selected world bank. At runtime it starts at [0x020a3d1c] + 0x498. Slot offset 0x9aac holds the layout ID. The supported field uses layout 0. The normal outdoor world has map ID 65535. Interior rooms use separate records.

Original field routine 0x0218bb00 accepts integer world X from 4 through 83 and Z from 4 through 99. It returns grid + 5 × ((world Z − 4) × 80 + world X − 4). Tile (0,0) is the upper left. Its center is world (4.5,4.5). X increases to the right and Z downward. Row 95 contains genuine saved flowers.

The first two bytes are the stored item ID, little-endian. The remaining three bytes are instance attributes. The move preserves every bit, including attributes whose exact meanings vary between species. The browser checks the expected ID and all three expected attribute bytes before writing. An empty destination requires five zero bytes.

## Planting soil

The game’s spontaneous flower placement at 0x021891d0 checks bit 15 of the field terrain attributes and checks for an empty tile. Its random neighbor chooser only considers the first 80 rows. The shovel reads the entire field through the wider coordinate bounds. The editor checks all 96 rows.

During normal shovel use, the game called 0x02040d90 with the target at actor + 0x6e4 and the player’s position at actor + 0x2c. On the observed garden soil, it returned 0 and the original event wrote the digging animation (13), then the hole (2). The classifier invokes the field’s boundary, terrain and obstruction checks. It rejects terrain bit 16 and requires bit 17 on diggable ground.

The offline builder runs the original Japanese ARM9 routines on each tile center. It accepts only terrain that allows natural planting and returns shovel result 0 from all four directions. Existing supported plant tokens are lifted on the emulated copy while testing their former positions. Original buildings and obstacles stay in place. The builder intersects three field sessions from two saved towns and one additional treehouse-size check.

| Retail field snapshot | Passing cells |
| --- | ---: |
| Planted garden, camera near the bush | 3,285 |
| Same save after cold boot, camera at the dorm entrance | 3,285 |
| Separate shop save with different resident house placements | 3,333 |
| Staged field with three early-game small treehouses | 3,285 |
| Shared normal-layout mask | **3,235** |

An early save held small treehouses (ID 45) at (19,61), (67,73) and (31,85). The established town held large treehouses (46) on the same plots. The mature town restores its house sizes during startup. For the comparison, the test supplied the three actual smaller records again at the original field initialization step 0x02165f4c. The loaded grid retained all three smaller records. The game returned the same planting mask with either size at these addresses. The editor found 3,144 eligible empty tiles in the early save, 3,222 in the garden save and 3,223 in the shop save.

The mask constrains candidate soil. Live objects and occupied records further reduce the number of available destinations. A building type appearing in a location outside the verified configurations protects that entire 16×16 block and adjoining blocks. Examples of protected locations include the dorm door at (72,38), the treehouse no-dig marker at (52,77), and the map corner at (0,0). The Mandrake at (40,48) in the shop save is shown as read-only. Its stored ID 339 has a separate branch in the original day-change logic at 0x021b62f0.

## Native results

A player used the shovel and bag to plant the berry. The next game day it became a Blackberry Bush with ID 324. A separate ordinary save was made with the matured bush at (45,69). The comparison runs used disposable copies of that save and the unmodified Japanese revision 1 ROM.

| Object | Source → destination | Complete record | Result after cold boot |
| --- | --- | --- | --- |
| Blackberry Bush | (45,69) → (48,69) | 44 01 00 00 00 | Source empty, bush at the destination |
| Yellow Marguerite | (50,25) → (48,69) | 9a 01 02 00 00 | Source empty, flower and its 02 attribute at the destination |

For each move, the inverse restored all 524,288 bytes exactly. The bush move changed four bytes in the two object records and two world checksum bytes. The flower move changed six bytes in the two object records. Its checksum happened to have the same value. The other world bank and all four player records were preserved.

For a separate rendering check, the five-byte records from each tested battery were placed in the matching outdoor checkpoint before replaying the garden walk with ordinary buttons. On the two bush runs the avatar stopped at the same world coordinates (51.08, 76.41). The only differing pixels were the bush’s former and new positions on the lower screen. The flower rendered in that same patch of soil. Private review images are in Verified-garden-save-editor.zip in the existing Integrated successor review folder.

## Reproduction

scripts/build_outdoor_geometry.py accepts private outdoor DeSmuME checkpoints and the pristine Japanese revision 1 ROM. The retail ROM SHA-256 is f23309b01a333c97fd6da0af64ddc1190f9c61e0d6b4ac2ec5460d59103c9386. The checked-in JSON is the result of running the builder on the four field checkpoints. The SHA-256 of the 960 raw mask bytes is 7c8659a853b0111d1d461ff7b2d92bf722c85bae0bfff703bd9220461924d820.

scripts/test_outdoor_edits.mjs checks native size, indexing, inverse moves, blocked terrain, occupied and stale targets, unrecognized layouts, unknown building placements and retained metadata. Bundle it with the project's esbuild. An optional path to the private raw garden save also exercises the complete existing save-bank export and reparse for both plants. Source battery SHA-256 ec5d09c86355616fcb3b383df442c48ecbb1ebd3761b8080f34d59adc23e5abe.
