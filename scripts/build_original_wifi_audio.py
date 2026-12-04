"""Export the separate Japanese DS Nintendo Wi-Fi setup utility sound library."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import io
import json
import mmap
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf
from ndspy import fnt, lz10
from build_original_ds_audio import (
    ROM_HASH,
    RATE,
    ROOT,
    RENDERER,
    bank_programs,
    canonical_ogg,
    digest,
    object_filename,
    verify_public,
    wave_preview,
    word,
)
from build_original_ds_audio_renderer import build as build_renderer
from original_ds_packs import PackWriter, publish
from original_index_shards import write_shards, publish_shards

PREFIX = "assets/ds/original-wifi-audio"
PARENT = "dwc/utility.bin"
PATH = "sound/sound_data.sdat.l"
SHA = "7523ea4f11ac7a332d1c29bd12641e21afe4a365a449565de3b132ae9ff02b45"
WIFI_HASH = "db8ee36170897f60791f713b7669c50a125e62c6ad775fda98466c85fe48e81e"
STORED_HASH = "5cac9adcbbd9c5645820a2a3a37fc28b481631289bc7375815a890882dc9ecb4"
SAMPLE = "Nintendo Wi-Fi setup samples"
CUES = "Nintendo Wi-Fi setup sounds"
PARTS = "Nintendo Wi-Fi setup components"


def extract(rom):
    with (
        rom.open("rb") as handle,
        mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as game,
    ):
        if digest(game) != ROM_HASH:
            raise ValueError("Expected the clean Japanese DS revision 1")
        names, names_len, fat = struct.unpack_from("<III", game, 0x40)
        fid = fnt.load(game[names : names + names_len]).idOf(PARENT)
        a, b = struct.unpack_from("<2I", game, fat + fid * 8)
        utility = game[a:b]
    if digest(utility) != WIFI_HASH:
        raise ValueError("Unexpected network utility")
    names, names_len, fat, fat_len = struct.unpack_from("<4I", utility)
    member = fnt.load(utility[names : names + names_len]).idOf(PATH)
    a, b = struct.unpack_from("<2I", utility, fat + member * 8)
    packed = utility[a:b]
    sdat = lz10.decompress(packed)
    if not (
        member == 393
        and fat_len == 394 * 8
        and digest(packed) == STORED_HASH
        and digest(sdat) == SHA
    ):
        raise ValueError("Utility sound member failed its identity check")
    return packed, sdat, a


def synth_archive(events, cues, bank, waves):
    # SSAR entry offsets and branch targets are relative to one shared event stream.
    # The desktop player reads SSEQ containers. Supply the unchanged stream,
    # original instruments and original waves, then begin at the selected cue.
    stand = (
        struct.pack(
            "<4sHHIHH4sII",
            b"SSEQ",
            0xFEFF,
            0x100,
            28 + len(events),
            16,
            1,
            b"DATA",
            12 + len(events),
            28,
        )
        + events
    )
    entries = [
        [],
        [],
        [struct.pack("<6H", 1, 0, 0, 65535, 65535, 65535)],
        [struct.pack("<2H", 2, 0)],
        [],
        [],
        [],
        [],
    ]
    for _, bank_id, volume, cp, pp, pl in cues:
        if bank_id != 0:
            raise ValueError("Unexpected setup cue bank")
        entries[0].append(struct.pack("<HHHBBBB2x", 0, 0, bank_id, volume, cp, pp, pl))
    info = bytearray(40)
    info[:4] = b"INFO"
    for t, records in enumerate(entries):
        off = len(info)
        struct.pack_into("<I", info, 8 + 4 * t, off)
        info += struct.pack("<I", len(records)) + bytes(4 * len(records))
        for i, record in enumerate(records):
            struct.pack_into("<I", info, off + 4 + 4 * i, len(info))
            info += record
    struct.pack_into("<I", info, 4, len(info))
    fat = bytearray(60)
    fat[:12] = struct.pack("<4sII", b"FAT ", 60, 3)
    area = bytearray(struct.pack("<4sII", b"FILE", 0, 3))
    base = 64 + len(info) + len(fat)
    for i, blob in enumerate((stand, bank, waves)):
        area += bytes((-(base + len(area))) & 31)
        struct.pack_into("<II", fat, 12 + i * 16, base + len(area), len(blob))
        area += blob
    struct.pack_into("<I", area, 4, len(area))
    head = bytearray(64)
    head[:16] = struct.pack("<4sHHIHH", b"SDAT", 0xFEFF, 0x100, base + len(area), 64, 3)
    struct.pack_into(
        "<8I", head, 16, 0, 0, 64, len(info), 64 + len(info), len(fat), base, len(area)
    )
    return bytes(head + info + fat + area)


def render_cue(executable, wrapper, idx, start):
    proc = subprocess.run(
        [str(executable), str(wrapper), str(idx), "12", str(start)],
        capture_output=True,
        timeout=20,
        check=True,
    )
    if not proc.stdout or len(proc.stdout) % 4:
        raise ValueError(f"Invalid PCM for Wi-Fi cue {idx}")
    pcm = np.frombuffer(proc.stdout, dtype="<i2").reshape(-1, 2)
    if not np.any(pcm):
        return None, len(pcm)
    with io.BytesIO() as out:
        with sf.SoundFile(
            out, "w", samplerate=RATE, channels=2, format="OGG", subtype="VORBIS"
        ) as stream:
            for i in range(0, len(pcm), 2048):
                stream.write(pcm[i : i + 2048])
        ogg = canonical_ogg(out.getvalue(), digest(proc.stdout))
    with sf.SoundFile(io.BytesIO(ogg)) as check:
        if len(check) != len(pcm) or check.samplerate != RATE or check.channels != 2:
            raise ValueError("Wi-Fi sequence preview changed format")
    return ogg, len(pcm)


def catalog(rom, work, exe):
    packed, sdat, nested_offset = extract(rom)
    writer = PackWriter(work / "packs", PREFIX)
    compressed = writer.add(packed, "application/octet-stream")
    decoded = writer.add(sdat, "application/octet-stream")
    info = word(sdat, 24)
    fat = word(sdat, 32)
    files = [
        struct.unpack_from("<II", sdat, fat + 12 + i * 16)
        for i in range(word(sdat, fat + 8))
    ]
    if [sdat[a : a + 4] for a, n in files] != [b"SSAR", b"SBNK", b"SWAR"]:
        raise ValueError("Unexpected Wi-Fi members")
    rows = []
    assets = []

    def record(key, fmt, cat, label, member):
        return dict(
            id="audio:wifi:" + key,
            kind="audio",
            category=cat,
            source_container=PARENT,
            member=[393] + member,
            native_path=PATH,
            format=fmt,
            label_en=label,
            status="component",
        )

    def native(obj, field, ref, offset, blob, filename):
        assets.append((obj, field, ref, offset, len(blob), digest(blob), filename))

    def playable(obj, media, mime):
        ref = writer.add(media, mime)
        native(
            obj,
            "preview",
            ref,
            0,
            media,
            obj["id"].replace(":", "_")
            + "."
            + {"audio/ogg": "ogg", "audio/flac": "flac", "audio/wav": "wav"}[mime],
        )
        obj["status"] = "preview"

    bundle = record("container", "LZ10 SDAT", PARTS, "Wi-Fi setup sound archive", [])
    bundle.update(
        storage_encoding="Nintendo LZ10",
        utility_offset=nested_offset,
        decoded_length=len(sdat),
        decoded_sha256=SHA,
    )
    native(bundle, "original", compressed, 0, packed, "wifi_setup_sound_data.sdat.l")
    native(bundle, "decoded", decoded, 0, sdat, "wifi_setup_sound_data.sdat")
    rows.append(bundle)
    blobs = [sdat[a : a + n] for a, n in files]
    sequence, bank, wave = blobs
    seq_at, bank_at, wave_at = [a for a, _ in files]
    ar = record("SSAR:0", "SSAR", PARTS, "Wi-Fi setup sequence archive", [1, 0])
    ar.update(file_id=0, decoded_container_offset=seq_at)
    native(ar, "original", decoded, seq_at, sequence, "wifi_setup.ssar")
    rows.append(ar)
    event_at = word(sequence, 24)
    n = word(sequence, 28)
    cues = [struct.unpack_from("<iH4B", sequence, 32 + i * 12) for i in range(n)]
    if (
        n != 23
        or event_at != 32 + 12 * n
        or any(c[0] < 0 or c[0] >= len(sequence) - event_at for c in cues)
    ):
        raise ValueError("Invalid cue or entry point")
    events = sequence[event_at:]
    wrapper = work / "renderer-input.sdat"
    wrapper.write_bytes(synth_archive(events, cues, bank, wave))
    ar.update(cue_count=n, shared_event_bytes=len(events))
    for i, (offset, bank_id, volume, cp, pp, pl) in enumerate(cues):
        row = record(f"CUE:0:{i}", "SSAR cue", CUES, f"Wi-Fi setup cue {i}", [1, 0, i])
        row.update(
            file_id=0,
            sequence_archive_id=ar["id"],
            bank_id="audio:wifi:BANK:0",
            cue_index=i,
            event_offset=offset,
            volume=volume,
            channel_priority=cp,
            player_priority=pp,
            native_player_index=pl,
            decoded_container_offset=seq_at,
            status_note="The original download is the shared sequence archive. This cue retains its native entry point.",
        )
        native(row, "original", decoded, seq_at, sequence, "wifi_setup.ssar")
        native(
            row,
            "cue_record",
            decoded,
            seq_at + 32 + i * 12,
            sequence[32 + i * 12 : 44 + i * 12],
            f"wifi_setup_cue_{i:02d}_descriptor.bin",
        )
        output, frames = render_cue(exe, wrapper, i, offset)
        if output is not None:
            playable(row, output, "audio/ogg")
            row.update(
                channels=2,
                sample_rate=RATE,
                preview_duration_seconds=round(frames / RATE, 6),
                preview_limit_seconds=12,
                rendered_from_native=True,
            )
        else:
            row["status_note"] = (
                "No audible samples in the original cue's bounded preview."
            )
        rows.append(row)
    programs = bank_programs(bank, [0, 65535, 65535, 65535])
    for pg in programs:
        for region in pg.get("regions", []):
            if "sample_id" in region:
                region["sample_id"] = region["sample_id"].replace(
                    "audio:", "audio:wifi:", 1
                )
    bk = record("BANK:0", "SBNK", PARTS, "Wi-Fi setup sound bank", [2, 0])
    bk.update(
        file_id=1,
        decoded_container_offset=bank_at,
        programs=programs,
        wave_archive_ids=["audio:wifi:WAVEARC:0", None, None, None],
    )
    native(bk, "original", decoded, bank_at, bank, "wifi_setup.sbnk")
    rows.append(bk)
    w = record("WAVEARC:0", "SWAR", PARTS, "Wi-Fi setup wave archive", [3, 0])
    count = word(wave, 56)
    w.update(file_id=2, decoded_container_offset=wave_at, samples=count)
    native(w, "original", decoded, wave_at, wave, "wifi_setup.swar")
    rows.append(w)
    offsets = [word(wave, 60 + 4 * i) for i in range(count)] + [word(wave, 8)]
    for i, (a, b) in enumerate(zip(offsets, offsets[1:])):
        blob = wave[a:b]
        row = record(
            f"WAVE:0:{i}", "Embedded SWAV", SAMPLE, f"Wi-Fi setup sample {i}", [3, 0, i]
        )
        row.update(
            file_id=2, decoded_container_offset=wave_at + a, wave_archive_id=w["id"]
        )
        native(
            row,
            "original",
            decoded,
            wave_at + a,
            blob,
            f"wifi_setup_sample_{i:02d}.swav.bin",
        )
        output, mime, meta = wave_preview(blob)
        row.update(meta)
        if output is not None:
            playable(row, output, mime)
        rows.append(row)
    packs = writer.finish()
    for row, key, ref, ofs, n, sha, name in assets:
        row[key] = dict(
            url=ref["url"],
            offset=ref["offset"] + ofs,
            length=n,
            mime=ref["mime"],
            filename=name,
            sha256=sha,
        )
    if len(rows) != 37 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Wi-Fi catalog missing an entry")
    pages = write_shards(rows, work / "shards", PREFIX + "/index", chunk_size=100)
    doc = dict(
        schema=1,
        previews_first=True,
        source=dict(
            romSha256=ROM_HASH,
            revision="Japanese Rev 1",
            path=PARENT,
            sha256=WIFI_HASH,
            member=393,
            internal_path=PATH,
            storedSha256=STORED_HASH,
            decodedSha256=SHA,
            renderer=RENDERER,
        ),
        count=len(rows),
        playable=sum(r["status"] == "preview" for r in rows),
        categories=dict(Counter(r["category"] for r in rows)),
        shards=pages,
    )
    (work / "original-wifi-audio.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    return rows, doc, packed, sdat


def verify(work, rows, doc, packed, sdat):
    all_ids = {r["id"] for r in rows}
    for page in doc["shards"]:
        name = object_filename(page["url"])
        raw = (work / "shards" / name).read_bytes()
        if (
            digest(raw) + ".json.gz" != name
            or len(json.loads(gzip.decompress(raw))["records"]) != page["count"]
        ):
            raise ValueError("Changed wireless catalog page")
    for row in rows:
        for field in ("original", "decoded", "preview", "cue_record"):
            desc = row.get(field)
            if not desc:
                continue
            file = work / "packs" / object_filename(desc["url"])
            with file.open("rb") as fp:
                fp.seek(desc["offset"])
                data = fp.read(desc["length"])
            if len(data) != desc["length"] or digest(data) != desc["sha256"]:
                raise ValueError(f"Invalid {field} range")
            if field == "original":
                ref = (
                    packed
                    if row["id"] == "audio:wifi:container"
                    else sdat[
                        row["decoded_container_offset"] : row[
                            "decoded_container_offset"
                        ]
                        + len(data)
                    ]
                )
                if data != ref:
                    raise ValueError("Published native bytes differ")
            if field == "preview":
                with sf.SoundFile(io.BytesIO(data)) as aud:
                    if (
                        aud.samplerate != row["sample_rate"]
                        or aud.channels != row["channels"]
                        or not len(aud)
                    ):
                        raise ValueError("Unreadable Wi-Fi preview")
        for rel in ("bank_id", "wave_archive_id", "sequence_archive_id"):
            if rel in row and row[rel] not in all_ids:
                raise ValueError("Broken Wi-Fi sound reference")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rom", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("--renderer", type=Path)
    p.add_argument("--publish", action="store_true")
    p.add_argument("--index", type=Path)
    args = p.parse_args()
    work = args.work.resolve()
    work.mkdir(exist_ok=True, parents=True)
    if args.index and not args.publish:
        p.error("--index requires --publish")
    exe = args.renderer.resolve() if args.renderer else build_renderer(work)
    rows, doc, packed, sdat = catalog(args.rom.resolve(), work, exe)
    verify(work, rows, doc, packed, sdat)
    if args.publish:
        publish(work / "packs", PREFIX)
        publish_shards(work / "shards", PREFIX + "/index")
        verify_public(doc, rows)
        if args.index:
            target = args.index.resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=target.parent) as td:
                tmp = Path(td) / target.name
                tmp.write_bytes((work / "original-wifi-audio.json").read_bytes())
                os.replace(tmp, target)
    print(
        f"{len(rows)} original Nintendo Wi-Fi setup sound records and {doc['playable']} playable previews."
    )


if __name__ == "__main__":
    main()
