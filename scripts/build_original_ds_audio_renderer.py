"""Build the pinned DS sequence synthesizer into a caller-owned scratch directory."""

import argparse
import hashlib
import os
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

REVISION = "77222d3657adff358fb4e610d3e56bb7ada8ec24"
SOURCE_ZIP = "8feeaaf9b42c145a640f1a7dc352bfa9a2feb3e4f8d97dc7ab2f3c7d6accc66d"
SOURCE = f"https://codeload.github.com/kode54/SSEQPlayer/zip/{REVISION}"


def build(work: Path) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    executable = work / ("ds-render.exe" if sys.platform == "win32" else "ds-render")
    with urlopen(SOURCE, timeout=30) as response:
        data = response.read(2 << 20)
    if hashlib.sha256(data).hexdigest() != SOURCE_ZIP:
        raise ValueError("The sequence renderer source hash has changed")
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        root = Path(tmp)
        with ZipFile(BytesIO(data)) as archive:
            for name in archive.namelist():
                leaf = Path(name).name
                if Path(leaf).suffix not in (".cpp", ".h", ".TXT"):
                    continue
                (root / leaf).write_bytes(archive.read(name))
        # Nitro samples use a signed predictor and the DS negative saturation bound.
        # A non-looping wave still contains a four-byte ADPCM header.
        codec = root / "SWAV.cpp"
        code = codec.read_text()
        for before, after in [
            (
                "int32_t predictedValue = origData[0] | (origData[1] << 8);",
                "int32_t predictedValue = static_cast<int16_t>(origData[0] | (origData[1] << 8));",
            ),
            (
                "int32_t stepIndex = origData[2] | (origData[3] << 8);",
                "int32_t stepIndex = origData[2] & 127;",
            ),
            ("predictedValue < -0x8000", "predictedValue < -0x7fff"),
            ("predictedValue = -0x8000;", "predictedValue = -0x7fff;"),
            (
                "this->nonLoopLength *= 8;",
                "this->nonLoopLength = static_cast<uint32_t>(this->data.size()) - this->loopOffset;",
            ),
        ]:
            if code.count(before) != 1:
                raise ValueError("Unexpected upstream sample decoder")
            code = code.replace(before, after)
        codec.write_text(code)
        bridge = Path(__file__).with_name("original_ds_audio_render.cpp").resolve()
        if sys.platform == "win32":
            vc = shutil.which("cl")
            args = [
                "cl",
                "/nologo",
                "/EHsc",
                "/O2",
                "/std:c++17",
                "/DNDEBUG",
                "/I.",
                str(bridge),
                *[p.name for p in sorted(root.glob("*.cpp"))],
                "/Fe:" + str(executable),
            ]
            if vc:
                subprocess.run(args, cwd=root, check=True)
            else:
                program_files = Path(
                    os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")
                )
                installers = sorted(
                    program_files.glob(
                        "Microsoft Visual Studio/*/*/VC/Auxiliary/Build/vcvars64.bat"
                    )
                )
                if not installers:
                    raise RuntimeError("Visual Studio C++ build tools are required")
                # Only the fixed, installed Visual Studio setup script runs in cmd.
                # Compiler arguments, including the user-selected scratch path, use argv.
                environment_script = root / "environment.cmd"
                environment_script.write_text(
                    f'@echo off\ncall "{installers[-1]}" >nul\nif errorlevel 1 exit /b 1\nset\n'
                )
                environment_text = subprocess.check_output(
                    ["cmd", "/d", "/c", environment_script.name],
                    cwd=root,
                    text=True,
                    errors="replace",
                )
                environment = {
                    line.split("=", 1)[0]: line.split("=", 1)[1]
                    for line in environment_text.splitlines()
                    if "=" in line and not line.startswith("=")
                }
                # Windows resolves a subprocess executable before applying its child env.
                compiler_path = next(
                    value for key, value in environment.items() if key.lower() == "path"
                )
                args[0] = shutil.which("cl", path=compiler_path) or "cl"
                subprocess.run(args, cwd=root, env=environment, check=True)
        else:
            subprocess.run(
                [
                    "c++",
                    "-O2",
                    "-std=c++17",
                    "-I.",
                    str(bridge),
                    *[p.name for p in sorted(root.glob("*.cpp"))],
                    "-o",
                    str(executable),
                ],
                cwd=root,
                check=True,
            )
    return executable


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    print(build(parser.parse_args().work.resolve()))
