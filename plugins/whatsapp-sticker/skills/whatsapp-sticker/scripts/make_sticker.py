#!/usr/bin/env python3
"""Turn a video, GIF or image into a WhatsApp-friendly sticker (animated GIF and WebP).

Usage example:
    python3 make_sticker.py clip.mp4 --text "your caption" --start 1.5 --speed 1.25

Outputs land in --outdir (default ./sticker-out): <name>.gif, <name>.webp,
preview.png (frames to eyeball) and report.json (measured facts about the results).
Run with --help for all options.
"""
import argparse
import base64
import hashlib
import itertools
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageStat

SIZE = 512
WEBP_LIMIT = 500 * 1024  # default, overridden by --webp-limit-kb
MARGIN = 16
STROKE_RATIO = 0.11
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def run(cmd: list[str], capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, text=True, capture_output=capture)


def find_font(explicit: str | None) -> str:
    if explicit:
        return explicit
    try:
        out = run(["fc-match", "-f", "%{family}|%{file}", "Impact:bold"], capture=True).stdout
        family, _, path = out.partition("|")
        if "impact" in family.lower() and Path(path).exists():
            return path
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    sys.exit("No bold font found. Pass --font /path/to/font.ttf (it must cover the accents you need).")


def probe(path: Path) -> dict:
    out = run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,duration:format=duration", "-of", "json", str(path)],
        capture=True,
    ).stdout
    data = json.loads(out)
    stream = data["streams"][0]
    duration = float(stream.get("duration") or data["format"].get("duration") or 0)
    return {"width": int(stream["width"]), "height": int(stream["height"]), "duration": duration}


def luma_profile(path: Path) -> list[tuple[float, float]]:
    """Average luma per frame as (time, luma). Used to find black frames at the edges."""
    out = run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-an", "-vf",
         "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-"],
        capture=True,
    ).stdout
    times = [float(m) for m in re.findall(r"pts_time:([\d.]+)", out)]
    lumas = [float(m) for m in re.findall(r"YAVG=([\d.]+)", out)]
    return list(zip(times, lumas))


def dark_edge_bounds(profile: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Return (start, end) in seconds that excludes near-black frames at the head and tail.

    Videos downloaded from social media often end with a few black frames. In a looping
    sticker they show up as a flash, so they are cut automatically.
    """
    if len(profile) < 10:
        return None
    lumas = sorted(l for _, l in profile)
    median = lumas[len(lumas) // 2]
    if median < 20:  # the whole clip is dark, nothing to compare against
        return None
    good = [i for i, (_, l) in enumerate(profile) if l >= 0.35 * median]
    if not good:
        return None
    first, last = good[0], good[-1]
    dt = profile[1][0] - profile[0][0]
    start = profile[first][0]
    end = profile[last][0] + dt
    if first == 0 and last == len(profile) - 1:
        return None
    return start, end


def snap_fps(fps: float) -> float:
    """GIF stores delays in hundredths of a second. Pick the fps that maps to a whole delay."""
    delay = max(2, round(100 / fps))
    return 100 / delay


def split_lines(words: list[str], count: int) -> list[list[str]]:
    count = max(1, min(count, len(words)))
    return [
        [" ".join(words[a:b]) for a, b in zip((0, *cuts), (*cuts, len(words)))]
        for cuts in itertools.combinations(range(1, len(words)), count - 1)
    ]


def best_font_size(lines: list[str], font_path: str, avail: int, cap: int = 120) -> float:
    ref = ImageFont.truetype(font_path, 100)
    widest = max(ref.getlength(line) for line in lines) / 100
    return min(cap, avail / (widest + 2 * STROKE_RATIO))


def output_size(info: dict, fit: str) -> tuple[int, int]:
    """Pixel size of the sticker. contain and cover are square; keep scales the longest side to
    SIZE and keeps the source aspect ratio (even dimensions, as the encoders need)."""
    if fit != "keep":
        return SIZE, SIZE
    ratio = info["width"] / info["height"]
    if ratio >= 1:
        return SIZE, max(2, round(SIZE / ratio / 2) * 2)
    return max(2, round(SIZE * ratio / 2) * 2), SIZE


def layout_text(text: str, font_path: str, line_count: int, upper: bool,
                width: int = SIZE) -> tuple[list[str], int]:
    if upper:
        text = text.upper()
    explicit = re.split(r"\s*(?:\n|\|)\s*", text.strip())
    avail = width - 2 * MARGIN
    if len(explicit) > 1:
        lines = [l for l in explicit if l]
        return lines, int(best_font_size(lines, font_path, avail))
    words = text.split()
    best: tuple[float, list[str]] | None = None
    for candidate in split_lines(words, line_count):
        size = best_font_size(candidate, font_path, avail)
        if best is None or size > best[0]:
            best = (size, candidate)
    assert best is not None
    return best[1], int(best[0])


def render_overlay(lines: list[str], font_size: int, font_path: str, position: str,
                   color: str, stroke_color: str, path: Path, size: tuple[int, int] = (SIZE, SIZE)) -> dict:
    width, height = size
    font = ImageFont.truetype(font_path, font_size)
    stroke = max(3, round(font_size * STROKE_RATIO))
    line_h = round(font_size * 1.12)
    block_h = line_h * len(lines)
    bottom_margin = 14
    top = {"bottom": height - block_h - bottom_margin, "top": bottom_margin,
           "center": (height - block_h) // 2}[position]
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        draw.text((width / 2, top + i * line_h + line_h / 2), line, font=font, fill=color,
                  stroke_width=stroke, stroke_fill=stroke_color, anchor="mm")
    img.save(path)
    return {"font_size": font_size, "lines": lines, "block_top": top, "block_height": block_h}


def build_video_filter(args, info: dict, window: tuple[float, float] | None, fps: float | None) -> str:
    parts = []
    if fps is not None:
        if window:
            parts.append(f"trim=start={window[0]:.3f}:end={window[1]:.3f}")
        parts.append(f"setpts=(PTS-STARTPTS)/{args.speed}")
    if args.clean:
        parts.append("deblock=filter=weak:block=8")
        parts.append("hqdn3d=3:2:5:5")
    if fps is not None:
        parts.append(f"fps={fps:.5f}")
    if args.fit == "keep":
        width, height = output_size(info, "keep")
        parts.append(f"scale={width}:{height}:flags=lanczos")
    elif args.fit == "cover":
        parts.append(f"scale={SIZE}:{SIZE}:force_original_aspect_ratio=increase:flags=lanczos")
        parts.append(f"crop={SIZE}:{SIZE}:(iw-{SIZE})*{args.crop_x}:(ih-{SIZE})/2")
    else:
        parts.append(f"scale={SIZE}:{SIZE}:force_original_aspect_ratio=decrease:flags=lanczos")
        # Top-aligned when text sits at the bottom, so any free space ends up under the picture
        # where the caption can use it instead of covering the subject.
        y = "(oh-ih)/2" if (args.text is None or args.position != "bottom") else "0"
        parts.append(f"pad={SIZE}:{SIZE}:(ow-iw)/2:{y}:black")
    return ",".join(parts)


def encode_animated(src: Path, overlay: Path | None, vf: str, out: Path, kind: str,
                    max_seconds: float, quality: int = 70) -> None:
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src)]
    if overlay:
        cmd += ["-loop", "1", "-i", str(overlay)]
        graph = f"[0:v]{vf}[v];[v][1:v]overlay=0:0:shortest=1[c]"
    else:
        graph = f"[0:v]{vf}[c]"
    if kind == "gif":
        # No dithering and a full 256-colour palette: WhatsApp re-encodes pasted GIFs, and
        # dither noise is what turns into datamosh-style smearing after that.
        graph += (";[c]split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];"
                  "[b][p]paletteuse=dither=none[o]")
        cmd += ["-filter_complex", graph, "-map", "[o]", "-an", "-t", f"{max_seconds}", "-loop", "0", str(out)]
    else:
        cmd += ["-filter_complex", graph, "-map", "[c]", "-an", "-t", f"{max_seconds}",
                "-c:v", "libwebp_anim", "-lossless", "0", "-quality", str(quality),
                "-compression_level", "6", "-loop", "0", str(out)]
    run(cmd)


def encode_static(src: Path, overlay: Path | None, vf: str, out: Path) -> None:
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src)]
    if overlay:
        cmd += ["-i", str(overlay)]
        graph = f"[0:v]{vf}[v];[v][1:v]overlay=0:0[c]"
    else:
        graph = f"[0:v]{vf}[c]"
    cmd += ["-filter_complex", graph, "-map", "[c]", "-frames:v", "1", str(out)]
    run(cmd)


def has_audio(path: Path) -> bool:
    probe_run = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                     "-of", "csv=p=0", str(path)], capture=True)
    return bool(probe_run.stdout.strip())


def encode_sticker_audio(src: Path, window: tuple[float, float], speed: float, max_seconds: float, out: Path) -> tuple[str, float]:
    """Mono Ogg Opus clip matching the sticker's cut and speed. Returns the base64 SHA-256 of the file and its length."""
    seconds = min((window[1] - window[0]) / speed, max_seconds)
    chain = f"atempo={speed}," if abs(speed - 1.0) > 0.001 else ""
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{window[0]:.3f}", "-t", f"{window[1] - window[0]:.3f}", "-i", str(src),
         "-vn", "-af", f"{chain}atrim=0:{seconds:.3f},aresample=48000", "-ac", "1", "-c:a", "libopus",
         "-b:a", "32k", "-application", "voip", str(out)])
    digest = base64.b64encode(hashlib.sha256(out.read_bytes()).digest()).decode("ascii")
    return digest, seconds


def sticker_exif(pack_name: str, publisher: str, sound_sha256: str | None = None) -> bytes:
    """EXIF payload that WhatsApp reads as sticker pack metadata (little-endian TIFF, custom tag 0x5741)."""
    fields = {"sticker-pack-id": "local.stickers", "sticker-pack-name": pack_name,
              "sticker-pack-publisher": publisher, "emojis": []}
    if sound_sha256:
        fields["sound-sha256"] = sound_sha256
    meta = json.dumps(fields, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    header = bytes([0x49, 0x49, 0x2A, 0x00, 0x08, 0x00, 0x00, 0x00, 0x01, 0x00, 0x41, 0x57, 0x07, 0x00])
    return header + struct.pack("<I", len(meta)) + struct.pack("<I", 0x16) + meta


def riff_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("not a WebP file")
    chunks: list[tuple[bytes, bytes]] = []
    pos = 12
    while pos + 8 <= len(data):
        tag = data[pos:pos + 4]
        size = struct.unpack("<I", data[pos + 4:pos + 8])[0]
        chunks.append((tag, data[pos + 8:pos + 8 + size]))
        pos += 8 + size + (size & 1)
    return chunks


def riff_pack(chunks: list[tuple[bytes, bytes]]) -> bytes:
    body = b"WEBP"
    for tag, payload in chunks:
        body += tag + struct.pack("<I", len(payload)) + payload + (b"\x00" if len(payload) & 1 else b"")
    return b"RIFF" + struct.pack("<I", len(body)) + body


def webp_canvas_size(chunks: list[tuple[bytes, bytes]]) -> tuple[int, int]:
    for tag, payload in chunks:
        if tag == b"VP8X":
            return (int.from_bytes(payload[4:7], "little") + 1, int.from_bytes(payload[7:10], "little") + 1)
        if tag == b"VP8 ":
            return (struct.unpack("<H", payload[6:8])[0] & 0x3FFF, struct.unpack("<H", payload[8:10])[0] & 0x3FFF)
        if tag == b"VP8L":
            bits = int.from_bytes(payload[1:5], "little")
            return ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
    raise ValueError("no image chunk found")


def add_sticker_exif(path: Path, pack_name: str, publisher: str, sound_sha256: str | None = None) -> None:
    """Attach the sticker EXIF chunk to a WebP (static or animated), creating a VP8X header when needed."""
    chunks = [c for c in riff_chunks(path.read_bytes()) if c[0] != b"EXIF"]
    if chunks[0][0] != b"VP8X":
        width, height = webp_canvas_size(chunks)
        has_alpha = any(tag == b"ALPH" for tag, _ in chunks)
        flags = 0x10 if has_alpha else 0x00
        vp8x = bytes([flags, 0, 0, 0]) + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
        chunks.insert(0, (b"VP8X", vp8x))
    head = bytearray(chunks[0][1])
    head[0] |= 0x08
    chunks[0] = (b"VP8X", bytes(head))
    chunks.append((b"EXIF", sticker_exif(pack_name, publisher, sound_sha256)))
    path.write_bytes(riff_pack(chunks))


def build_static_gif(png: Path, out: Path) -> None:
    """Two-frame GIF that looks static. WhatsApp on iPhone pastes a GIF as a sticker but a PNG or
    WebP as a photo, and a one-frame GIF is read as a photo-like file by some tools. Pillow merges
    identical frames, so the second frame differs by a 2x2 block of palette indices in the corner."""
    im = Image.open(png).convert("RGB")
    first = im.quantize(colors=255, dither=Image.Dither.NONE)
    second = first.copy()
    px = second.load()
    for x in range(2):
        for y in range(2):
            px[x, y] = (px[x, y] + 1) % 255
    first.save(out, save_all=True, append_images=[second], duration=[1000, 1000], loop=0, optimize=False)


HTML_TEMPLATE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Figurinha</title>
<style>
body{margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;padding:16px;box-sizing:border-box;font-family:system-ui,sans-serif;background:#f6f4ef;color:#1d1b17}
@media (prefers-color-scheme: dark){body{background:#161512;color:#efece4}}
img{width:min(100%,320px);height:auto;display:block}
p{margin:0;max-width:32ch;text-align:center;font-size:1rem;line-height:1.4}
</style></head><body>
<img src="data:image/gif;base64,__DATA__" alt="Figurinha">
<p>Segure a imagem, escolha copiar, abra o WhatsApp e cole na conversa.</p>
</body></html>
"""


def write_copy_page(gif: Path, out: Path) -> None:
    """Standalone HTML with the GIF embedded. Opened from the phone's storage, a browser lets the user
    press and hold the image to copy it, which a published artifact frame does not allow."""
    import base64
    data = base64.b64encode(gif.read_bytes()).decode()
    out.write_text(HTML_TEMPLATE.replace("__DATA__", data), encoding="utf-8")


def inspect(path: Path) -> dict:
    """Measure what was actually written. ffmpeg cannot decode animated WebP, Pillow can."""
    im = Image.open(path)
    frames = getattr(im, "n_frames", 1)
    lumas, total_ms = [], 0
    for i in range(frames):
        im.seek(i)
        total_ms += im.info.get("duration", 0) or 0
        lumas.append(ImageStat.Stat(im.convert("L")).mean[0])
    median = sorted(lumas)[len(lumas) // 2]
    dark = [i for i, l in enumerate(lumas) if median >= 20 and l < 0.35 * median]
    return {
        "file": path.name, "size_px": list(im.size), "frames": frames,
        "duration_s": round(total_ms / 1000, 2), "bytes": path.stat().st_size,
        "dark_frames": dark,
    }


def contact_sheet(path: Path, out: Path, count: int = 4) -> None:
    im = Image.open(path)
    frames = getattr(im, "n_frames", 1)
    picks = sorted({round(i * (frames - 1) / max(1, count - 1)) for i in range(count)})
    thumb = 256
    scale = thumb / max(im.size)
    cell = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
    sheet = Image.new("RGB", (cell[0] * len(picks), cell[1]))
    for slot, idx in enumerate(picks):
        im.seek(idx)
        sheet.paste(im.convert("RGB").resize(cell), (slot * cell[0], 0))
    sheet.save(out)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", type=Path, help="video, GIF or image")
    p.add_argument("--outdir", type=Path, default=Path("sticker-out"))
    p.add_argument("--name", help="output file stem (default: input name)")
    p.add_argument("--text", help="caption; use | or a newline to force line breaks")
    p.add_argument("--lines", type=int, default=2, help="auto-wrap the caption into this many lines (default 2)")
    p.add_argument("--position", choices=["bottom", "top", "center"], default="bottom")
    p.add_argument("--color", default="white")
    p.add_argument("--stroke-color", default="black")
    p.add_argument("--no-upper", action="store_true", help="keep the caption's own casing")
    p.add_argument("--font", help="path to a .ttf; must cover the caption's accents")
    p.add_argument("--start", type=float, help="seconds to cut from the beginning")
    p.add_argument("--end", type=float, help="end time in the source, in seconds")
    p.add_argument("--speed", type=float, default=1.0, help="playback speed multiplier (1.25 is a good first tweak)")
    p.add_argument("--fps", type=float, default=12.5, help="target fps; snapped to a whole GIF delay (12.5, 10, 20, 25)")
    p.add_argument("--max-seconds", type=float, default=6.0, help="output length cap in seconds")
    p.add_argument("--fit", choices=["keep", "contain", "cover"], default="keep",
                   help="keep (default) leaves the sticker at the source aspect ratio, longest side 512, "
                        "no bars, no crop; contain pads the whole frame with black to a square; cover "
                        "crops to a square")
    p.add_argument("--crop-x", type=float, default=0.5, help="with --fit cover, horizontal focus 0..1")
    p.add_argument("--no-clean", dest="clean", action="store_false", help="skip deblock and denoise")
    p.add_argument("--keep-dark-edges", action="store_true", help="do not auto-cut black frames at head and tail")
    p.add_argument("--html", action="store_true",
                   help="also write <name>.html, a page with the GIF embedded to press-and-hold copy (Android)")
    p.add_argument("--exif", action="store_true",
                   help="write sticker pack metadata (EXIF) into the WebP so WhatsApp treats it as a sticker")
    p.add_argument("--pack-name", default="Stickers", help="pack name stored with --exif")
    p.add_argument("--pack-publisher", default="", help="publisher name stored with --exif")
    p.add_argument("--audio", action="store_true",
                   help="also write <name>.ogg (mono Opus, same cut and speed) and store its SHA-256 in the WebP EXIF, for a sticker with sound")
    p.add_argument("--webp-limit-kb", type=int, default=500, help="size cap for the animated WebP (default 500)")
    p.add_argument("--formats", default="gif,webp", help="comma list of: gif, webp (an image input gets a two-frame static GIF and a static WebP)")
    args = p.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found in PATH")
    if not args.input.exists():
        sys.exit(f"input not found: {args.input}")

    args.outdir.mkdir(parents=True, exist_ok=True)
    name = args.name or args.input.stem
    is_image = args.input.suffix.lower() in IMAGE_EXTS
    info = probe(args.input)
    report: dict = {"source": {**info, "file": args.input.name}, "notes": []}

    window = None
    if not is_image:
        window = (args.start or 0.0, args.end or info["duration"])
        if not args.keep_dark_edges:
            bounds = dark_edge_bounds(luma_profile(args.input))
            if bounds:
                window = (max(window[0], bounds[0]), min(window[1], bounds[1]))
                report["notes"].append(f"auto-cut black edge frames, kept {window[0]:.2f}s to {window[1]:.2f}s")
        if window[1] - window[0] < 0.2:
            sys.exit("nothing left after trimming; check --start/--end")

    fps = None if is_image else snap_fps(args.fps)
    if fps and abs(fps - args.fps) > 0.01:
        report["notes"].append(f"fps snapped from {args.fps} to {fps:.2f} to fit GIF delay units")

    with tempfile.TemporaryDirectory() as tmp:
        overlay = None
        if args.text:
            font_path = find_font(args.font)
            out_size = output_size(info, args.fit)
            lines, size = layout_text(args.text, font_path, args.lines, not args.no_upper, out_size[0])
            overlay = Path(tmp) / "caption.png"
            report["caption"] = render_overlay(lines, size, font_path, args.position,
                                               args.color, args.stroke_color, overlay, out_size)
        vf = build_video_filter(args, info, window, fps)
        outputs: list[Path] = []
        sound_sha: str | None = None
        if args.audio:
            if is_image or not has_audio(args.input):
                sys.exit("--audio needs a video with an audio track")
            ogg = args.outdir / f"{name}.ogg"
            sound_sha, audio_seconds = encode_sticker_audio(args.input, window, args.speed, args.max_seconds, ogg)
            report["audio"] = {"file": ogg.name, "seconds": round(audio_seconds, 3), "bytes": ogg.stat().st_size, "sha256_b64": sound_sha}
            if ogg.stat().st_size > 1_000_000:
                sys.exit("audio is over 1 MB; shorten the clip")
        formats = [f.strip() for f in args.formats.split(",") if f.strip()]

        for kind in formats:
            out = args.outdir / f"{name}.{kind}"
            if is_image:
                if kind == "gif":
                    tmp_png = Path(tmp) / "static.png"
                    encode_static(args.input, overlay, vf, tmp_png)
                    build_static_gif(tmp_png, out)
                else:
                    encode_static(args.input, overlay, vf, out)
                    if args.exif:
                        add_sticker_exif(out, args.pack_name, args.pack_publisher)
                outputs.append(out)
                continue
            if kind == "webp":
                quality = 80
                limit = args.webp_limit_kb * 1024
                while True:
                    encode_animated(args.input, overlay, vf, out, "webp", args.max_seconds, quality)
                    if out.stat().st_size <= limit or quality <= 20:
                        break
                    quality -= 10
                report["webp_quality"] = quality
                if out.stat().st_size > limit:
                    report["notes"].append(f"WebP is still over {args.webp_limit_kb} KB at the lowest quality: shorten the clip or lower --fps")
            else:
                encode_animated(args.input, overlay, vf, out, "gif", args.max_seconds)
            if kind == "webp" and args.exif:
                add_sticker_exif(out, args.pack_name, args.pack_publisher, sound_sha)
                if out.stat().st_size > args.webp_limit_kb * 1024:
                    report["notes"].append("WebP exceeds the size cap after adding metadata")
            outputs.append(out)

    if args.html:
        gif_out = args.outdir / f"{name}.gif"
        if gif_out.exists():
            write_copy_page(gif_out, args.outdir / f"{name}.html")
        else:
            report["notes"].append("--html needs the gif format; nothing written")
    report["outputs"] = [inspect(o) for o in outputs]
    for o in report["outputs"]:
        if o["dark_frames"]:
            report["notes"].append(f"{o['file']} still has dark frames at {o['dark_frames']}")
    if outputs:
        contact_sheet(outputs[0], args.outdir / "preview.png")
    (args.outdir / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
