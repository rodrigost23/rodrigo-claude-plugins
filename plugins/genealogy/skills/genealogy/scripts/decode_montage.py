"""Extract JPEG data URLs from a saved tool-result file and write them as .jpg files.

Usage: python3 decode_montage.py INPUT_FILE OUTPUT_PREFIX
Writes OUTPUT_PREFIX.jpg for a single image, or OUTPUT_PREFIX_1.jpg, OUTPUT_PREFIX_2.jpg, ... for several.
"""

import base64
import re
import sys
from pathlib import Path

PATTERN = re.compile(r"data:image/jpeg;base64,([A-Za-z0-9+/=]+)")


def decode(input_file: Path, output_prefix: str) -> list[Path]:
    text = input_file.read_text(errors="ignore")
    matches = PATTERN.findall(text)
    if not matches:
        raise SystemExit("No JPEG data URL found in the input file.")
    written: list[Path] = []
    for index, payload in enumerate(matches, start=1):
        suffix = "" if len(matches) == 1 else f"_{index}"
        out = Path(f"{output_prefix}{suffix}.jpg")
        out.write_bytes(base64.b64decode(payload))
        written.append(out)
    return written


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    for path in decode(Path(sys.argv[1]), sys.argv[2]):
        print(path)


if __name__ == "__main__":
    main()
