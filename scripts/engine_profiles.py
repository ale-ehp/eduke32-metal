"""Verify the upstream revision, port version and test controls in each engine."""
import argparse
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
REVISION = dict(re.findall(r"^(VC_REV|VC_HASH)\s*:=\s*(\w+)$",
                           (ROOT / "EDUKE32_REVISION.mak").read_text(), re.MULTILINE))
BUILD = dict(re.findall(r"^(version|build_number)=([\d.]+)$",
                        (ROOT / "package/metal-version.sh").read_text(), re.MULTILINE))
ENGINE_ID = f"r{REVISION['VC_REV']}-{REVISION['VC_HASH']}-metal-{BUILD['version']}-beta"

QA_CONTROLS = (
    b"EDUKE32_METAL_QA_HIDDEN", b"EDUKE32_METAL_QA_OFFSCREEN", b"EDUKE32_METAL_QA_COMPARE",
    b"EDUKE32_METAL_BENCH", b"EDUKE32_METAL_OUTPUT", b"EDUKE32_METAL_CAPTURE",
    b"EDUKE32_METAL_UNBATCHED", b"EDUKE32_QA_BACKGROUND", b"ION_POLYMER_PROFILE_PHASES",
    b"ION_COMPARE_INITIAL_FRAME", b"room_batch_evidence", b"EDUKE32_AUDIO_TRACE",
)
DUKE_CONTROLS = (
    b"EDUKE32_METAL_QA_CAMERA", b"EDUKE32_METAL_EVIDENCE_MENU", b"ION_LOAD_BENCHMARK_SAVE",
    b"EDUKE32_MENU_TRACE",
)


def verify_engine(path, *, qa=False):
    data = path.read_bytes()
    if b"EDUKE32_METAL_DEPS" not in data:
        raise SystemExit(f"{path.name} is missing the Metal backend")
    if ENGINE_ID.encode() not in data:
        raise SystemExit(f"{path.name} does not match {ENGINE_ID}. Rebuild the engines.")
    if qa:
        controls = QA_CONTROLS + (DUKE_CONTROLS if path.name.startswith("eduke32") else ())
        missing = [key.decode() for key in controls if key not in data]
        if missing:
            raise SystemExit(f"{path.name} is missing QA controls: {', '.join(missing)}")
    else:
        controls = QA_CONTROLS + DUKE_CONTROLS + (b"EDUKE32_METAL_QA_", b"ION_POLYMER_", b"ION_MOTION_BENCH")
        for key in controls:
            if key in data:
                raise SystemExit(f"{path.name} contains the test control {key.decode()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qa", action="store_true", help="Also check the separate QA executables")
    args = parser.parse_args()
    for engine in ("eduke32", "voidsw"):
        verify_engine(Path(engine))
        if args.qa:
            verify_engine(Path(engine + "-qa"), qa=True)
    print(f"PASS engine build profiles {ENGINE_ID}")
