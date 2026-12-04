"""Build the original Japanese Rev 1 DS sound catalog and content-addressed media."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from io import BytesIO
import json
import mmap
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory
import wave

import numpy as np
import soundfile as sf
from ndspy import fnt
from numba import njit
from original_ds_packs import PackWriter, publish

ROM_HASH = "f23309b01a333c97fd6da0af64ddc1190f9c61e0d6b4ac2ec5460d59103c9386"
ARCHIVE_HASH = "5a0cabca84746e3020df7bb11d1977927d3d78a8a5cdb732968ca7fb9b677e5f"
PREFIX = "assets/ds/original-audio"
RENDERER = "kode54/SSEQPlayer@77222d3657adff358fb4e610d3e56bb7ada8ec24"
RATE = 32768
RENDER_VERSION = 2
ROOT = Path(__file__).resolve().parents[1]
NAMES = ("SEQ", "SEQARC", "BANK", "WAVEARC", "PLAYER", "GROUP", "PLAYER2", "STRM")
WORD = struct.Struct("<I")


def word(data, offset):
    return WORD.unpack_from(data, offset)[0]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def extract_archive(rom):
    with (
        rom.open("rb") as handle,
        mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as cart,
    ):
        if digest(cart) != ROM_HASH:
            raise ValueError("Expected the clean Japanese Nintendo DS revision 1")
        names, length, fat = struct.unpack_from("<3I", cart, 0x40)
        fid = fnt.load(cart[names : names + length]).idOf("sound_data.sdat")
        lo, hi = struct.unpack_from("<II", cart, fat + 8 * fid)
        data = cart[lo:hi]
    if digest(data) != ARCHIVE_HASH or data[:4] != b"SDAT":
        raise ValueError("Unexpected sound archive")
    return data


class Archive:
    def __init__(self, data):
        self.data = data
        self.sym, _, self.info, _, fat, _, _, _ = struct.unpack_from("<8I", data, 16)
        self.files = [
            struct.unpack_from("<II", data, fat + 12 + 16 * i)
            for i in range(word(data, fat + 8))
        ]
        if any(lo < 0 or lo + size > len(data) for lo, size in self.files):
            raise ValueError("Sound file outside archive")
        self.entries = []
        self.slot_counts = []
        for table in range(len(NAMES)):
            info_offset = word(data, self.info + 8 + 4 * table)
            symbol_offset = word(data, self.sym + 8 + 4 * table)
            if not info_offset:
                self.slot_counts.append(0)
                self.entries.append([])
                continue
            start = self.info + info_offset
            sym = self.sym + symbol_offset
            count = word(data, start)
            self.slot_counts.append(count)
            rows = []
            for index in range(count):
                relative = word(data, start + 4 + 4 * index)
                if not relative:
                    continue
                ptr = word(data, sym + 4 + 4 * index) if symbol_offset else 0
                name = (
                    data[self.sym + ptr : data.index(0, self.sym + ptr)].decode("cp932")
                    if ptr
                    else ""
                )
                rows.append((index, name, self.info + relative))
            self.entries.append(rows)

    def sequences(self):
        for index, name, info in self.entries[0]:
            fid, unknown, bank, volume, channel_priority, player_priority, player = (
                struct.unpack_from("<HHHBBBB", self.data, info)
            )
            yield (
                index,
                name,
                fid,
                bank,
                volume,
                channel_priority,
                player_priority,
                player,
            )


def preview_key(seq):
    index, name, fid, bank, volume, channel_prio, _, _ = seq
    seconds = 24 if name.startswith(("BGM", "SEQ")) else 12
    return f"{fid}-{bank}-{volume}-{channel_prio}-{seconds}"


def make_sequence_previews(archive, executable, sdat, cache, workers):
    cache.mkdir(parents=True, exist_ok=True)
    unique = {}
    for seq in archive.sequences():
        unique.setdefault(preview_key(seq), seq)

    def generate(item):
        key, seq = item
        out = cache / (key + ".ogg")
        meta = cache / (key + ".json")
        prior = json.loads(meta.read_text()) if meta.exists() else {}
        if prior.get("render_version") == RENDER_VERSION and (
            out.exists() or prior.get("error")
        ):
            return
        if seq[4] == 0:
            meta.write_text(
                json.dumps(
                    dict(
                        error="The native sequence volume is zero.",
                        render_version=RENDER_VERSION,
                    )
                ),
                encoding="utf-8",
            )
            return
        seconds = int(key.split("-")[-1])
        idx = seq[0]
        failure = None
        try:
            proc = subprocess.run(
                [str(executable), str(sdat), str(idx), str(seconds)],
                capture_output=True,
                timeout=35,
            )
            if proc.returncode:
                failure = f"Sequence renderer exited with code {proc.returncode}."
            elif len(proc.stdout) % 4:
                failure = "Sequence renderer returned a partial stereo sample."
            else:
                pcm = np.frombuffer(proc.stdout, dtype="<i2").reshape(-1, 2)
                if not len(pcm) or not np.any(pcm):
                    failure = f"The sequence produced no audible samples in its {seconds}-second preview window."
                else:
                    if out.exists() and prior.get("pcm_sha256") == digest(proc.stdout):
                        prior["render_version"] = RENDER_VERSION
                        meta.write_text(json.dumps(prior), encoding="utf-8")
                        return
                    with BytesIO() as buffer:
                        with sf.SoundFile(
                            buffer,
                            mode="w",
                            samplerate=RATE,
                            channels=2,
                            format="OGG",
                            subtype="VORBIS",
                        ) as stream:
                            for start in range(0, len(pcm), 2048):
                                stream.write(pcm[start : start + 2048])
                        encoded = buffer.getvalue()
                    with sf.SoundFile(BytesIO(encoded)) as check:
                        if (
                            check.samplerate != RATE
                            or len(check) != len(pcm)
                            or check.channels != 2
                        ):
                            raise ValueError(
                                "Encoded sequence preview length or channel count changed"
                            )
                    out.write_bytes(encoded)
                    meta.write_text(
                        json.dumps(
                            dict(
                                frames=len(pcm),
                                limit_seconds=seconds,
                                sample_rate=RATE,
                                channels=2,
                                render_version=RENDER_VERSION,
                                pcm_sha256=digest(proc.stdout),
                            )
                        ),
                        encoding="utf-8",
                    )
        except subprocess.TimeoutExpired:
            failure = f"The sequence did not finish its bounded {seconds}-second preview render."
        if failure:
            meta.write_text(
                json.dumps(
                    dict(
                        error=failure,
                        limit_seconds=seconds,
                        render_version=RENDER_VERSION,
                    )
                ),
                encoding="utf-8",
            )

    with ThreadPoolExecutor(max_workers=workers) as executor:
        for n, _ in enumerate(executor.map(generate, unique.items()), 1):
            if n % 160 == 0:
                print(f"Sequence renders {n}/{len(unique)}", flush=True)


IMA_STEPS = np.array(
    [
        7,
        8,
        9,
        10,
        11,
        12,
        13,
        14,
        16,
        17,
        19,
        21,
        23,
        25,
        28,
        31,
        34,
        37,
        41,
        45,
        50,
        55,
        60,
        66,
        73,
        80,
        88,
        97,
        107,
        118,
        130,
        143,
        157,
        173,
        190,
        209,
        230,
        253,
        279,
        307,
        337,
        371,
        408,
        449,
        494,
        544,
        598,
        658,
        724,
        796,
        876,
        963,
        1060,
        1166,
        1282,
        1411,
        1552,
        1707,
        1878,
        2066,
        2272,
        2499,
        2749,
        3024,
        3327,
        3660,
        4026,
        4428,
        4871,
        5358,
        5894,
        6484,
        7132,
        7845,
        8630,
        9493,
        10442,
        11487,
        12635,
        13899,
        15289,
        16818,
        18500,
        20350,
        22385,
        24623,
        27086,
        29794,
        32767,
    ],
    dtype=np.int32,
)
IMA_CHANGE = np.array([-1, -1, -1, -1, 2, 4, 6, 8], dtype=np.int32)


@njit
def decode_adpcm(data, predictor, step):
    result = np.empty(2 * len(data), dtype=np.int16)
    for i in range(len(result)):
        nibble = (int(data[i // 2]) >> (4 * (i & 1))) & 15
        scale = IMA_STEPS[step]
        difference = scale >> 3
        if nibble & 1:
            difference += scale >> 2
        if nibble & 2:
            difference += scale >> 1
        if nibble & 4:
            difference += scale
        predictor = max(
            -32767,
            min(
                32767, predictor - difference if nibble & 8 else predictor + difference
            ),
        )
        result[i] = predictor
        step = max(0, min(88, step + IMA_CHANGE[nibble & 7]))
    return result


@njit
def ogg_crc(data):
    crc = 0
    for byte in data:
        crc ^= int(byte) << 24
        for bit in range(8):
            crc = ((crc << 1) ^ (0x04C11DB7 if crc & 0x80000000 else 0)) & 0xFFFFFFFF
    return crc


def canonical_ogg(data, pcm_hash):
    # libogg chooses a fresh serial for each encode. Use one derived from the
    # decoded audio so rebuilding identical pages retains their storage URLs.
    out = bytearray(data)
    pos = 0
    serial = int(pcm_hash[:8], 16)
    while pos < len(out):
        if out[pos : pos + 4] != b"OggS":
            raise ValueError("Unrecognized Ogg page")
        segments = out[pos + 26]
        end = pos + 27 + segments + sum(out[pos + 27 : pos + 27 + segments])
        if end > len(out):
            raise ValueError("Truncated Ogg page")
        struct.pack_into("<II", out, pos + 14, serial, word(out, pos + 18))
        struct.pack_into("<I", out, pos + 22, 0)
        checksum = ogg_crc(np.frombuffer(bytes(out[pos:end]), dtype=np.uint8))
        struct.pack_into("<I", out, pos + 22, checksum)
        pos = end
    return bytes(out)


def native_id(table, index, child=None):
    return f"audio:{table}:{index}" + (f":{child}" if child is not None else "")


def safe_name(name):
    return re.sub(r"[^\w.-]+", "_", name).strip("_.")[:100] or "unnamed"


def basic(table, index, label, category, fmt, info):
    return dict(
        id=native_id(table, index),
        kind="audio",
        category=category,
        source_container="sound_data.sdat",
        member=[NAMES.index(table), index],
        native_symbol=label,
        label_en=label.replace("_", " ") if label else f"{table} {index}",
        format=fmt,
        status="component",
        info_offset=info,
    )


def bank_programs(data, archives):
    programs = []
    for program in range(word(data, 56)):
        entry = 60 + 4 * program
        kind = data[entry]
        if kind == 0:
            continue
        pos = int.from_bytes(data[entry + 1 : entry + 4], "little")
        if not 0 < pos < len(data):
            raise ValueError("Invalid bank program offset")
        if 1 <= kind <= 3:
            regions = [(0, 127, kind, pos)]
        elif kind == 16:
            low, high = data[pos : pos + 2]
            regions = [
                (
                    n,
                    n,
                    struct.unpack_from("<H", data, pos + 2 + 12 * (n - low))[0],
                    pos + 4 + 12 * (n - low),
                )
                for n in range(low, high + 1)
            ]
        elif kind == 17:
            low = 0
            regions = []
            for i, high in enumerate(data[pos : pos + 8]):
                if high == 0 and i:
                    break
                base = pos + 8 + 12 * i
                regions.append(
                    (low, high, struct.unpack_from("<H", data, base)[0], base + 2)
                )
                low = high + 1
        else:
            programs.append(dict(program=program, native_type=kind, status="unknown"))
            continue
        parsed = []
        for low, high, typ, addr in regions:
            sample, slot, note, attack, decay, sustain, release, pan = (
                struct.unpack_from("<HH6B", data, addr)
            )
            record = dict(
                low=low,
                high=high,
                type=typ,
                root_note=note,
                adsr=[attack, decay, sustain, release],
                pan=pan,
            )
            if typ == 1:
                record.update(wave_index=sample, wave_archive_slot=slot)
                if slot < len(archives) and archives[slot] != 65535:
                    record["sample_id"] = native_id("WAVE", archives[slot], sample)
            elif typ == 2:
                record["duty"] = sample
            else:
                record["native_params"] = [sample, slot]
            parsed.append(record)
        programs.append(dict(program=program, native_type=kind, regions=parsed))
    return programs


def sample_pcm(data):
    fmt, loop, rate, timer, loop_words, length = struct.unpack_from("<BBHHHI", data)
    size = (loop_words + length) * 4
    if size != len(data) - 12 or not rate:
        raise ValueError("Inconsistent embedded wave size or sample rate")
    payload = data[12:]
    if fmt == 0:
        pcm = np.frombuffer(payload, dtype=np.int8).astype(np.int16) << 8
    elif fmt == 1:
        pcm = np.frombuffer(payload, dtype="<i2")
    elif fmt == 2:
        start, flags = struct.unpack_from("<hH", payload)
        step = flags & 127
        if step >= len(IMA_STEPS):
            raise ValueError("ADPCM step index outside DS range")
        pcm = decode_adpcm(np.frombuffer(payload[4:], dtype=np.uint8), start, step)
    else:
        return None, dict(codec=f"unknown {fmt}", sample_rate=rate)
    loop_frame = (
        loop_words * 4
        if fmt == 0
        else loop_words * 2
        if fmt == 1
        else max(0, loop_words - 1) * 8
    )
    meta = dict(
        codec=("PCM8", "PCM16", "IMA ADPCM")[fmt],
        sample_rate=rate,
        native_timer=timer,
        loop_enabled=bool(loop),
        loop_start_sample=int(loop_frame),
        samples=len(pcm),
        channels=1,
        duration_seconds=round(len(pcm) / rate, 6),
    )
    return pcm, meta


def wave_preview(raw):
    pcm, meta = sample_pcm(raw)
    if pcm is None:
        return None, None, meta
    with BytesIO() as output:
        with wave.open(output, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(meta["sample_rate"])
            wav.writeframes(pcm.astype("<i2", copy=False).tobytes())
        wavdata = output.getvalue()
    if len(wavdata) < 1150:
        return wavdata, "audio/wav", meta
    with BytesIO() as output:
        sf.write(output, pcm, meta["sample_rate"], format="FLAC", subtype="PCM_16")
        encoded = output.getvalue()
    if len(encoded) >= len(wavdata):
        return wavdata, "audio/wav", meta
    # A lossless decode must reproduce every signed PCM sample.
    decoded, rate = sf.read(BytesIO(encoded), dtype="int16")
    if rate != meta["sample_rate"] or not np.array_equal(decoded, pcm):
        raise ValueError("FLAC sample round trip failed")
    return encoded, "audio/flac", meta


def build_catalog(archive, previews, out_dir):
    from original_index_shards import write_shards

    data = archive.data
    writer = PackWriter(out_dir / "packs", PREFIX)
    originals = []
    browser = []
    records = []
    payloads = {}
    file_refs = {}
    for fid, (offset, length) in enumerate(archive.files):
        payload = data[offset : offset + length]
        file_refs[fid] = writer.add(payload, "application/octet-stream")
        payloads[fid] = (payload, digest(payload))

    def original(row, ref, offset, length, sha, name):
        originals.append((row, ref, offset, length, sha, name))

    def preview(row, payload, mime, suffix):
        ref = writer.add(payload, mime)
        browser.append((row, ref, digest(payload), safe_name(row["id"]) + "." + suffix))
        row["status"] = "preview"

    sequence_offsets = {i: at for i, _, at in archive.entries[0]}
    for seq in archive.sequences():
        idx, sym, fid, bid, volume, cp, pp, pl = seq
        category = {
            "BGM": "Music",
            "SE": "Sound effects",
            "VOX": "Voices",
            "VOICE": "Voices",
        }.get(sym.partition("_")[0], "Sequences")
        row = basic("SEQ", idx, sym, category, "SSEQ", sequence_offsets[idx])
        payload, sha = payloads[fid]
        if payload[:4] != b"SSEQ":
            raise ValueError("Invalid sequence member")
        row.update(
            file_id=fid,
            container_offset=archive.files[fid][0],
            bank_id=native_id("BANK", bid),
            player_id=native_id("PLAYER", pl),
            volume=volume,
            channel_priority=cp,
            player_priority=pp,
        )
        original(
            row,
            file_refs[fid],
            0,
            len(payload),
            sha,
            f"SEQ_{idx:04d}_{safe_name(sym)}.sseq",
        )
        key = preview_key(seq)
        metadata = json.loads((previews / (key + ".json")).read_text())
        if "error" in metadata:
            row["status_note"] = (
                "The native sequence volume is zero."
                if volume == 0
                else metadata["error"]
            )
        else:
            ogg = canonical_ogg(
                (previews / (key + ".ogg")).read_bytes(), metadata["pcm_sha256"]
            )
            with sf.SoundFile(BytesIO(ogg)) as stream:
                if (
                    len(stream) != metadata["frames"]
                    or stream.channels != 2
                    or stream.samplerate != RATE
                ):
                    raise ValueError("Invalid published Ogg preview")
            preview(row, ogg, "audio/ogg", "ogg")
            row.update(
                channels=2,
                sample_rate=RATE,
                preview_duration_seconds=round(metadata["frames"] / RATE, 6),
                preview_limit_seconds=metadata["limit_seconds"],
                rendered_from_native=True,
            )
        records.append(row)

    for idx, sym, at in archive.entries[2]:
        fid, _, *wa = struct.unpack_from("<6H", data, at)
        payload, sha = payloads[fid]
        if payload[:4] != b"SBNK":
            raise ValueError("Invalid sound bank")
        row = basic("BANK", idx, sym, "Sound banks", "SBNK", at)
        row.update(
            file_id=fid,
            container_offset=archive.files[fid][0],
            wave_archive_ids=[
                None if a == 65535 else native_id("WAVEARC", a) for a in wa
            ],
            programs=bank_programs(payload, wa),
            status_note="Instrument definitions and their original wave archive references.",
        )
        original(
            row,
            file_refs[fid],
            0,
            len(payload),
            sha,
            f"BANK_{idx:04d}_{safe_name(sym)}.sbnk",
        )
        records.append(row)

    sample_entries = {}
    for idx, sym, at in archive.entries[3]:
        fid = struct.unpack_from("<H", data, at)[0]
        payload, sha = payloads[fid]
        if payload[:4] != b"SWAR":
            raise ValueError("Invalid wave archive")
        row = basic("WAVEARC", idx, sym, "Wave archives", "SWAR", at)
        count = word(payload, 56)
        native_offset = archive.files[fid][0]
        row.update(
            file_id=fid,
            container_offset=native_offset,
            samples=count,
            status_note="Contains original DS wave samples.",
        )
        original(
            row,
            file_refs[fid],
            0,
            len(payload),
            sha,
            f"WAVEARC_{idx:03d}_{safe_name(sym)}.swar",
        )
        records.append(row)
        starts = [word(payload, 60 + 4 * k) for k in range(count)] + [word(payload, 8)]
        for child in range(count):
            start, stop = starts[child : child + 2]
            raw = payload[start:stop]
            checksum = digest(raw)
            if stop < start + 12 or stop > len(payload):
                raise ValueError("Invalid wave extent")
            sample = basic("WAVEARC", idx, sym, "Wave samples", "Embedded SWAV", at)
            sample.update(
                id=native_id("WAVE", idx, child),
                member=[3, idx, child],
                file_id=fid,
                label_en=f"{sym.replace('_', ' ')} \u00b7 sample {child}",
                container_offset=native_offset + start,
                wave_archive_id=native_id("WAVEARC", idx),
            )
            original(
                sample,
                file_refs[fid],
                start,
                len(raw),
                checksum,
                f"{safe_name(sym)}_sample_{child:03d}.swav.bin",
            )
            if checksum not in sample_entries:
                encoded, mime, meta = wave_preview(raw)
                cached = (
                    (writer.add(encoded, mime), digest(encoded)) if encoded else None
                )
                sample_entries[checksum] = cached, meta
            cached, meta = sample_entries[checksum]
            sample.update(meta)
            if cached:
                ref, sh = cached
                extension = "wav" if ref["mime"] == "audio/wav" else "flac"
                sample["status"] = "preview"
                browser.append(
                    (sample, ref, sh, safe_name(sample["id"]) + "." + extension)
                )
            else:
                sample["status_note"] = (
                    "The native wave encoding has no browser preview."
                )
            records.append(sample)

    for idx, sym, at in archive.entries[4]:
        max_sequences, mask, heap = struct.unpack_from("<HHI", data, at)
        n = 8
        row = basic("PLAYER", idx, sym, "Sound players", "SDAT player record", at)
        row.update(
            max_sequences=max_sequences,
            channel_mask=mask,
            heap_bytes=heap,
            container_offset=at,
        )
        raw = data[at : at + n]
        ref = writer.add(raw, "application/octet-stream")
        original(row, ref, 0, n, digest(raw), f"PLAYER_{idx:02d}_{safe_name(sym)}.bin")
        records.append(row)
    for idx, sym, at in archive.entries[5]:
        count = word(data, at)
        n = 4 + count * 8
        raw = data[at : at + n]
        row = basic("GROUP", idx, sym, "Sound groups", "SDAT group record", at)
        row.update(
            container_offset=at,
            group_entries=[
                list(struct.unpack_from("<BHxI", raw, 4 + k * 8)) for k in range(count)
            ],
        )
        original(
            row,
            writer.add(raw, "application/octet-stream"),
            0,
            n,
            digest(raw),
            f"GROUP_{idx:02d}_{safe_name(sym)}.bin",
        )
        records.append(row)
    packs = writer.finish()
    for row, ref, offset, n, sha, filename in originals:
        row["original"] = dict(
            url=ref["url"],
            offset=ref["offset"] + offset,
            length=n,
            mime=ref["mime"],
            filename=filename,
            sha256=sha,
        )
    for row, ref, sh, filename in browser:
        row["preview"] = {**ref, "sha256": sh, "filename": filename}
    actual = {r["id"] for r in records}
    if len(actual) != len(records):
        raise ValueError("Non-unique audio IDs")
    for row in records:
        if "bank_id" in row and row["bank_id"] not in actual:
            raise ValueError("Missing sequence bank")
        if "player_id" in row and row["player_id"] not in actual:
            raise ValueError("Missing sequence player")
        for program in row.get("programs", []):
            for region in program.get("regions", []):
                if "sample_id" in region and region["sample_id"] not in actual:
                    region["status"] = "unresolved native wave reference"
    counts = {
        k: sum(r["category"] == k for r in records)
        for k in sorted({r["category"] for r in records})
    }
    index = dict(
        schema=1,
        previews_first=True,
        source=dict(
            romSha256=ROM_HASH,
            revision="Japanese Rev 1",
            path="sound_data.sdat",
            sha256=ARCHIVE_HASH,
            renderer=RENDERER,
        ),
        count=len(records),
        categories=counts,
        native_slots=dict(zip(NAMES, archive.slot_counts)),
        populated_slots={NAMES[k]: len(v) for k, v in enumerate(archive.entries)},
        playable=sum(r["status"] == "preview" for r in records),
        shards=write_shards(
            records, out_dir / "shards", PREFIX + "/index", chunk_size=200
        ),
    )
    (out_dir / "original-audio.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return records, packs, index


def object_filename(url):
    from urllib.parse import unquote, urlsplit

    return unquote(urlsplit(url).path).rsplit("/", 1)[-1]


def check_local(index, out, original):
    import gzip
    from collections import Counter
    from contextlib import ExitStack

    records = []
    page_counts = Counter()
    with ExitStack() as handles:
        packs = {}
        for path in (out / "packs").glob("*.pack"):
            fp = handles.enter_context(path.open("rb"))
            if hashlib.file_digest(fp, "sha256").hexdigest() != path.stem:
                raise ValueError("Wrong local pack hash")
            packs[path.name] = handles.enter_context(
                mmap.mmap(fp.fileno(), 0, access=mmap.ACCESS_READ)
            )
        for shard in index["shards"]:
            name = object_filename(shard["url"])
            zipped = (out / "shards" / name).read_bytes()
            if digest(zipped) + ".json.gz" != name:
                raise ValueError("Wrong shard hash")
            group = json.loads(gzip.decompress(zipped))["records"]
            if (
                len(group) != shard["count"]
                or sum("preview" in r for r in group) != shard["preview_count"]
            ):
                raise ValueError("Wrong shard count or preview count")
            for record in group:
                page_counts[record["category"]] += 1
                for field in ("original", "preview"):
                    part = record.get(field)
                    if not part:
                        continue
                    pack = packs[object_filename(part["url"])]
                    left, length = part["offset"], part["length"]
                    payload = pack[left : left + length]
                    if len(payload) != length or digest(payload) != part["sha256"]:
                        raise ValueError("Invalid entry range")
                    if field == "original":
                        at = record["container_offset"]
                        if original[at : at + length] != payload:
                            raise ValueError("Native media bytes differ from SDAT")
                    elif (
                        payload[:4]
                        != {
                            "audio/ogg": b"OggS",
                            "audio/flac": b"fLaC",
                            "audio/wav": b"RIFF",
                        }[part["mime"]]
                    ):
                        raise ValueError("Unexpected browser media format")
            records.extend(group)
    if len(records) != index["count"] or dict(page_counts) != index["categories"]:
        raise ValueError("Catalog count mismatch")
    return records


def verify_public(index, records):
    import gzip
    from urllib.request import Request, urlopen

    # Every uploaded pack is hash-checked by publish(). Additionally prove
    # range/CORS behavior for a real native or playable member of each pack.
    selections = {}
    for r in records:
        for name in ("original", "preview"):
            part = r.get(name)
            if part and (
                part["url"] not in selections
                or part["length"] < selections[part["url"]]["length"]
            ):
                selections[part["url"]] = part

    def verify(part):
        left = part["offset"]
        right = left + part["length"] - 1
        req = Request(
            part["url"],
            headers={
                "Range": f"bytes={left}-{right}",
                "Origin": "https://darkenedforest.github.io",
            },
        )
        with urlopen(req, timeout=45) as response:
            if response.status != 206 or not response.headers.get(
                "Content-Range", ""
            ).startswith(f"bytes {left}-{right}/"):
                raise ValueError("Server did not honor media byte range")
            if response.headers.get("Access-Control-Allow-Origin") not in (
                "*",
                "https://darkenedforest.github.io",
            ):
                raise ValueError("Browser origin cannot read media")
            if digest(response.read()) != part["sha256"]:
                raise ValueError("Public media range failed SHA-256")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(verify, selections.values()))
    shard = index["shards"][0]
    with urlopen(
        Request(
            shard["url"],
            headers={
                "Origin": "https://darkenedforest.github.io",
                "Accept-Encoding": "gzip",
            },
        ),
        timeout=45,
    ) as response:
        page = response.read()
        if page[:2] == b"\x1f\x8b":
            page = gzip.decompress(page)
        if len(json.loads(page)["records"]) != shard["count"]:
            raise ValueError("Public JSON page mismatch")
    return len(selections)


def main():
    from build_original_ds_audio_renderer import build
    from original_index_shards import publish_shards

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument(
        "work",
        type=Path,
        help="Dedicated workspace for original media, derived previews and pack validation",
    )
    parser.add_argument("--renderer", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument(
        "--index", type=Path, help="Copy verified root catalog here after publication"
    )
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if args.index and not args.publish:
        parser.error("--index needs --publish")
    data = extract_archive(args.rom)
    archive = Archive(data)
    sdat = work / "sound_data.sdat"
    sdat.write_bytes(data)
    exe = args.renderer.resolve() if args.renderer else build(work)
    make_sequence_previews(archive, exe, sdat, work / "previews", args.workers)
    rows, packs, index = build_catalog(archive, work / "previews", work)
    check_local(index, work, data)
    if args.publish:
        publish(work / "packs", PREFIX)
        publish_shards(work / "shards", PREFIX + "/index")
        verify_public(index, rows)
        if args.index:
            from os import replace

            dest = args.index.resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=dest.parent) as temp:
                pending = Path(temp) / dest.name
                pending.write_bytes((work / "original-audio.json").read_bytes())
                replace(pending, dest)
    print(
        f"{len(rows)} original records, {index['playable']} playable previews, {len(packs)} media packs"
    )


if __name__ == "__main__":
    main()
