# G4 original minigame resource inventory – 2026-12-24

This is a read-only source audit of the user's existing G4 extraction in the sibling online project. No quest or dialogue is implemented. No game audio was played, fetched externally, or generated.

| Native resource | SHA-256 | Verified contents |
| --- | --- | --- |
| minigame/runway/minigame_runway.tarc | 47774a6e09c2a32e2123f2a088527ca0652adbaccae54e8dec17f14338d7fc78 | 130 original members: 96 NoteData, 20 NoteData_TC4, 9 FukidashiData, 5 PopUpData. |
| minigame/sing/minigame_sing.tarc | 28848c482adcceaa7ea9c9afcac3cbd048bec3056272789cfb11ca4d8b60dd50 | 34 members, original info and sound data; musical contents not transcribed. |
| ui/menu_minigame_runway.tarc | f283fb0da4c65a3e9ea875e6b5f8d3e4d60b92f0d45414d7d0fbca954578567a | Four original members: minigame_runway.arc (523,560 decoded bytes, DARC), three DMST members (NPC, demo, PC). Original runway numbers, effects, speech-bubble and control BCLIM resources. |
| ui/menu_singminigame.tarc | dc14c4037e2feec4c365857094eefedf4a24f612b2794ac40fba8fb827c9971d | Original singminigame.arc (190,120 decoded bytes, DARC), singminigame.dmst (666 decoded bytes). Original cursor/background and colored button resources. |

Read archive directories using existing `probe_gateway_crosswalk.parse_tbaf_header/parse_tbaf_entries`; payloads whose first byte is 0x11 are LZ11, some are already raw. Verified structure across all runway files:
- The 9 FukidashiData files: 32-bit LE record count, followed by 20–21 eight-byte records.
- The 116 NoteData variants: 32-bit LE record count, eight-byte header extension, 38–141 eight-byte records. Five inspected samples support candidate time field (u16), two-valued direction/side field, and small event type; no actual field semantics, units, scoring thresholds or runtime control loop are yet proven.
- Five PopUpData files: 32-bit LE count, 12–20 six-byte records.
- Both UI TARCs decode into actual DARC/DMST resources. No need to create substitute artwork for singing or runway.

Next source gate is native muted capture of actual challenge sequence with known ordinary player controls, to connect the source event records to displayed cues, scoring and time base. The existing G4 town must maintain consistent G4 art; the standalone Game 1 chalkboard sequence is a separately authorized source-specific adaptation, not invented. No new dialogue until approved.

## Game 1 punishment source located

The user's local Hack library contains the original US Game 1 Nintendo DS ROM, `Magician's Quest - Mysterious Times (USA) (En,Fr,Es).nds`, 134,217,728 bytes, header MAGIC QUEST / YNNE, SHA-256 `5c1d3e9cb8a5351f9c949bc758d9aed94479abc17eb41b6d93cbe8d4e15cca36`. There is also an existing 65,536-byte battery save belonging to a separate US ROM copy. Original EN extracted file tree exists under Hack/Extracted/DS/Magician's Quest/root, including script/event, talkfigs/0eng, board, and model directories. These are locally authorized files; no Internet ROM/music retrieval. The installed py-desmume module is available, and the sibling G3 source probes show the safe pattern of isolated temporary ROM + battery copies and ordinary emulated input. The existing DS3 chalkboard translation tooling is for static classroom teaching cards, not evidence of Game 1's punishment mechanic. Next native capture must use a copy of a matching saved game (verify same game code and ROM content before pairing) or start a fresh isolated profile; never touch the user's original save. Capture initial menu, enter the game, intentionally leave without saving only on that isolated copy, then reopen and observe the original lecture and chalkboard sequence, including inputs and completion; muted audio throughout. Do not report any actual punishment asset or mechanics as verified yet.
