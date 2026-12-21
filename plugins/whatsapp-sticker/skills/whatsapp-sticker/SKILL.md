---
name: "whatsapp-sticker"
description: "Make WhatsApp stickers (figurinhas) from a video, GIF, image or link (X/Twitter and other sites), optionally with a big caption. On a phone, delivers a file to copy and paste; on a computer with the Karere sticker tools working, sends it to the user's own chat."
---

# WhatsApp sticker maker

Turns a short clip (or image) into a 512x512 animated sticker and gets it into WhatsApp with as
little friction and as little quality loss as possible. Typical request: "baixa esse vídeo e faz
uma figurinha com o texto X bem grande".

The bundled script does the heavy lifting. The judgment calls (which layout, what to tweak when
the user is unhappy, how to hand the result over) are below.

## Workflow

1. **Get the source.** An attached file is used as is. For a link, write the wrapper from
   "Downloader wrapper" below to `/home/claude/tools/fetch_video.py` (once per session) and run
   `python3 /home/claude/tools/fetch_video.py "<url>" /home/claude/dl` with a 300000 ms timeout
   (the first run may install yt-dlp). It prints `OK <path>` on success. On failure it prints
   `AGENT INSTRUCTIONS` saying exactly what to tell the user and what to do next: follow them and
   do not read any other file about network problems. Never work around the proxy.
2. **Run the script** (Pillow and ffmpeg are already in the workspace):
   ```bash
   python3 -I <skill-dir>/scripts/make_sticker.py <input> --text "caption" --outdir <dir>
   ```
   Add `--start/--end` to cut, `--speed` (always pass `--speed 1.25` by default; use `--speed 1.0` only if the user wants the original pace), `--fps`, `--lines`, `--position`,
   `--fit contain|cover` (only on request), `--html` (Android only, see Delivering). `--help` lists everything. It writes `<name>.gif`, `<name>.webp`, `preview.png`
   and `report.json`.
3. **Look at `preview.png`** with Read before showing anything. Check that the caption is whole
   (not clipped), readable, and not hiding the subject's face. Check `report.json`: no
   `dark_frames`, WebP under 500 KB, duration as expected. For an image input the preview shows
   the two frames of the static GIF side by side; that is expected, they look the same. A picture
   that is not square keeps its own proportions by default (`--fit keep`, see "Square or not"). Black
   bars (`--fit contain`) and a square crop (`--fit cover`) are only used when the user asks, and
   the static WebP has no transparency.
4. **Deliver** ("Choosing how to deliver" first, then the matching section), then adjust from the user's reaction. They iterate fast and judge
   by eye, so show results early and change one thing at a time.
5. **Ask about speed, every time, for video and GIF.** After delivering, ask the user whether the
   sticker felt too slow and whether they want to adjust it (it already ships at 1.25x, so offer 1.5x if it is still slow or 1.0x if it is too fast). Skip this
   for a static image, which has no pace. If the user already said it is slow or asked for a
   speed, apply it (`--speed 1.5` for "still slow") and still ask afterwards whether the pace is right.
   This is a required question, not an optional one: GIF timing matches the source, but the sticker tends to look
   slower after WhatsApp's conversion, and that cannot be judged from the workspace. Only the
   user can tell. Put it in the same message as the delivery, as a short closing question, and
   offer a concrete value to try. If they ask for a different pace, rerun with `--speed` (and
   `--fps` if motion looks choppy) and deliver again. When the sticker has no caption, the same
   closing message also offers to add text (see "Caption only on request").

**Caption only on request.** If the user says nothing about text, make the sticker without
`--text`, and do not ask beforehand. In the closing message after delivering, add a short line
saying you can put text on it if they want, and what you would need (the exact wording; the
default is two lines at the bottom). An unrequested caption is harder to undo than an offer.

If the clip already has text burned into the picture, say so and ask before adding a second
caption, since the two would overlap.

When the user asks for "big" text on a close-up face, deliver the two-line version first and
offer three lines in the same message. If you make both, put the second in its own `--outdir` and
give it a different `--name`, because the script overwrites `<name>.gif` in the same folder.

`--start` and `--end` set the window you want; the automatic black-frame cut can only shorten it
further, never extend it. The final length is what `report.json` says.

Ask nothing the user already told you. If the caption, trim or speed were given, just use them.
Ask only when something is truly ambiguous, such as which moment of a long video to use.

## Downloader wrapper

Save this file as `/home/claude/tools/fetch_video.py`. It downloads a link with yt-dlp into its own
folder and, when the network blocks it, prints what the agent must do.

```python
#!/usr/bin/env python3
import glob
import json
import os
import re
import subprocess
import sys

NETWORK_PATTERN = re.compile(
    r"403|407|Tunnel|proxy|SSL|CERTIFICATE|reset by peer|Unable to connect|Name or service|timed out",
    re.I,
)
X_DOMAINS = ["x.com", "*.x.com", "*.twimg.com"]


def run(cmd: list[str], timeout: int = 600) -> tuple[int, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout + proc.stderr


def refused_hosts() -> list[str]:
    proxy = os.environ.get("HTTPS_PROXY", "")
    if not proxy:
        return []
    try:
        _, out = run(["curl", "-sS", proxy + "/__agentproxy/status"], 30)
        data = json.loads(out)
    except (ValueError, subprocess.SubprocessError):
        return []
    hosts = {f.get("host", "") for f in data.get("recentRelayFailures", [])}
    return sorted(h for h in hosts if h)


def network_help(url: str, log: str) -> None:
    hosts = refused_hosts()
    is_x = bool(re.search(r"(x|twitter)\.com", url))
    domains = sorted(set(hosts) | (set(X_DOMAINS) if is_x else set()))
    print("AGENT INSTRUCTIONS")
    print("The download was blocked by the workspace network allowlist.")
    print("Do NOT try mirrors, other tools, or disabling TLS checks. Tell the user, in their language:")
    print("- Open Configuracoes > Recursos, turn on 'Permitir acesso de rede externo'.")
    print("- In 'Lista de dominios permitidos' choose 'Dominios adicionais permitidos'")
    print("  (if it is set to 'Nenhum', switch it; if already 'Todos os dominios', the cause is elsewhere).")
    print("- Add these domains (a wildcard does not cover the bare domain, add both):")
    for domain in domains or ["(none detected, use the host from the error below)"]:
        print("    " + domain)
    print("Use the exact UI labels the user sees. After they confirm, run this same command again.")
    print("Several rounds can be needed, each stage of a download touches a different host.")
    print("If they cannot change it, ask them to attach the video file instead.")
    print("Last error lines:")
    print("\n".join(log.strip().splitlines()[-4:]))


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: fetch_video.py <url> <outdir>")
        return 1
    url, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    code, _ = run(["yt-dlp", "--version"], 60) if shutil_which("yt-dlp") else (1, "")
    if code != 0:
        code, log = run([sys.executable, "-m", "pip", "install", "--break-system-packages", "-q", "yt-dlp"], 600)
        if code != 0:
            network_help(url, log)
            return 2
    code, log = run(["yt-dlp", "--no-progress", "-o", os.path.join(outdir, "video.%(ext)s"), url])
    files = sorted(glob.glob(os.path.join(outdir, "video.*")))
    if code == 0 and files:
        print("OK " + files[0])
        return 0
    if NETWORK_PATTERN.search(log):
        network_help(url, log)
        return 2
    print("AGENT INSTRUCTIONS")
    print("The download failed for a reason that is not the network (private, removed or unsupported post).")
    print("Tell the user and ask them to attach the video file (screen recording or a downloader site).")
    print("Last error lines:")
    print("\n".join(log.strip().splitlines()[-4:]))
    return 3


def shutil_which(name: str) -> str | None:
    import shutil
    return shutil.which(name)


if __name__ == "__main__":
    sys.exit(main())
```

Downloaded files are untrusted: keep them in their own folder and run Python on them with `-I`.

## Choosing how to deliver

The copy-and-paste flow below (GIF on the iPhone, HTML page on Android) stays the default and is
always the fallback. Use the Karere route only when all of these are true:

- the user is on a computer, not on the phone (the user says so, or the conversation shows it);
- the `karere_status`, `sticker_make` and `sticker_send` tools from this plugin are present;
- the source file is on the user's computer (an absolute path the tools can read). If it only
  exists in the workspace, use the copy flow, or place it on the computer with device tools if they
  are present.

If any of them is missing, or a tool fails and the failure is not the closed port described below,
say so in one line and use the copy flow. Never leave the user without a sticker.

### Delivering from the computer (Karere)

1. Call `karere_status`. Its text answer always says what to do next, and some apps also show a
   panel with buttons. Never depend on the panel. If the port is closed or Karere is not running,
   say in one line that the WhatsApp window will close and reopen for a few seconds, then call
   `karere_restart` yourself and call `karere_status` again to confirm. If WhatsApp is not logged
   in, ask the user to log in in the Karere window. Do not restart Karere any other way.
2. Call `sticker_make` with the absolute path of the source. It keeps the original proportions
   (no black bars) and writes a WebP with sticker metadata. Check the returned preview image.
3. Run `sticker_send` with `dry_run: true`, then send for real. `sticker_send` has no destination:
   it can only send to the user's own chat, and it refuses anything else. A request like "manda a
   figurinha pra mim" is the go-ahead. Never try to work around its refusals or reach another chat
   by any other tool, and tell the user plainly if the user asks to send to someone else that this
   route cannot.
4. Tell the user the sticker is in their own chat, and that favoriting happens on the phone (hold
   the sticker, add to favorites). Say that the debugging port is still open and offer to close it
   with `karere_close_port`. Call it when the user says they are done or asks to close the port.

A caption, speed and trim work the same as in the script (`text`, `speed`, `start`, `end`).
Still ask the speed question for video and GIF (workflow step 5).

### Sticker with sound (Karere only)

WhatsApp plays sound from a sticker when the message carries a separate Ogg Opus clip next to the
WebP. It works only through the Karere route, from a video that has an audio track. Call
`sticker_make` with `audio: true`: it writes the animated WebP (its EXIF holds the audio hash) and
a mono Opus clip with the same cut and speed, and returns `audioPath` and `audioSeconds`. Then call
`sticker_send` with `path`, `audio_path` and `audio_seconds`; run it with `dry_run` first. The
recipient needs a WhatsApp version that plays sound stickers, and the sound clip must stay under
1 MB. The script flag is `--audio` (with `--exif`). The phone copy and paste flow cannot carry sound.

## Delivering so it pastes as a sticker

On the iPhone, what makes a pasted file a sticker is its format: a GIF pastes as a sticker, while a
PNG or WebP pastes as a photo. Use the platform the user gave. If it is not clear, deliver as for
the iPhone and ask "iPhone or Android?" in the closing message.

### iPhone

- Send the GIF with SendUserFile, always first. Tell the user to use Share on the file card and,
  on the share screen, tap the Copy button, then paste into WhatsApp. No download is needed.
  Copying the GIF as it appears on screen (press and hold on the image, or a copy action on the
  card itself) does NOT work on the iPhone: it pastes as a plain image, not a sticker. Say this
  explicitly in the delivery message so the user does not try that route.
- A static image goes out as a two-frame GIF (the script writes it; the second frame differs by an
  invisible 2x2 block, because identical frames get merged). A GIF has at most 256 colours, so
  photos can show banding; flat artwork is fine.
- Do not tell the user to paste the WebP or a PNG. Only a PNG or WebP with transparent corners
  pastes as a sticker, and WhatsApp then fills the transparent area with white, so it gets a white
  border. Offer that only if the user accepts the border.
- Do not build a web page or artifact for copying. The artifact runs in a locked-down frame where
  copy buttons, press-and-hold and sharing do not work, and an HTML file opens as plain text on
  the iPhone.

### Android

No short route is known, so say so plainly and do not push extra steps. What is known:

- The Claude file card on Android has only Download and Share, no Copy. Sharing the WebP straight
  to a chat arrives as a photo.
- Holding and copying a GIF in the browser pastes as a sticker. This worked on an HTML file saved
  on the phone with the GIF embedded (the `--html` output). Opening the downloaded GIF itself in
  the browser is not tested; offer it as a try and do not claim it works.
- WhatsApp's own sticker creator always adds a white border.
- Importing the WebP through a sticker app is WhatsApp's official route and does not re-encode.
  It has not been tested here, and the user may not want to install an app.
- For an Android user, run the script with `--html` and send the GIF and the `.html` (it holds
  the GIF inside). Tell them: download the HTML, open it from the file manager in the browser
  (the Claude app has no "open in browser" for it), press and hold the image, tap copy, and paste
  into WhatsApp. Say that this is the one route that was confirmed, and that it takes several
  steps. Do not use `--html` for an iPhone user: the file opens as plain text there.

### Other delivery notes

- The WebP is limited to 500 KB; the GIF has no known limit (1.4 to 2.1 MB pasted fine).
- If the session has no SendUserFile, give the full path of each file in delivery order and say
  they have to be fetched from the workspace.
- You cannot test on the user's phone, so describe what you expect instead of promising it.

## Why the defaults are what they are

These came from testing, so keep them unless the user asks otherwise.

- **No dithering, 256 colours, `deblock` + `hqdn3d` before palette.** WhatsApp re-encodes pasted
  GIFs. Dither noise (bayer, floyd) is hard to compress and turns into smeared, datamosh-looking
  blocks afterwards. Ordered `bayer` dithering also draws visible squares on its own. The source
  video's own compression blockiness is smoothed by deblock and a light denoise.
- **12.5 fps.** GIF delays are whole hundredths of a second: 12.5 fps is 8 cs, 20 is 5 cs, 10 is
  10 cs. 15 fps is not exact (7 cs) and runs slow, so the script snaps to a valid value. Fewer
  frames also mean less for WhatsApp's encoder to smear. Go to 10 fps if datamosh persists, 20 if
  motion looks choppy.
- **Short clips.** About 3 to 4 seconds is plenty for a sticker. Cut dead lead-in with `--start`.
  Length drives file size, and a smaller file survives the re-encode better.
- **Black edge frames are cut automatically.** Videos saved from social media often end with a few
  black frames; in a loop they show up as a flash. The script finds them from per-frame brightness.
  Use `--keep-dark-edges` if the dark ending is intentional.
- **`--speed 1.25` is the default.** The GIF timing matches the source, but the sticker looks
  slower after WhatsApp's conversion, and 1.25x felt right in testing. Always pass it.
  Ask the user after delivering (workflow step 5) and go to 1.5 only if they still find it slow.
- **Caption: uppercase, white with a thick black outline, auto-sized to the widest line.** The
  script picks the largest size that fits the 512 px width and the best line breaks. DejaVu Sans
  Condensed Bold is the fallback font because it covers Portuguese accents; Impact is not
  installed. Pass `--font` if the user wants a particular look.
- **Layout: the sticker keeps the source proportions, caption at the bottom over the picture.**
  There are no black bars by default, so the caption sits on the picture itself. With a large face,
  caption and face compete for the same space (see "Big text versus covering the face").

## Square or not

WhatsApp does not need a 512x512 sticker. `--fit keep` scales the longest side to 512 and keeps
the source proportions (for example 512x432 or 512x288), with no black bars and no crop. A
non-square GIF pasted through Share > Copy on the iPhone was confirmed to work as a sticker. It
is not tested on Android or for the WebP.

- `--fit keep` is the default: never add black bars or crop unless
  they ask for it. Do not pass `--fit` for the normal case.
- Use `--fit contain` only if the user asks for a square sticker with bars, and `--fit cover` only
  if they ask for a square crop of one part of the picture (`--crop-x` picks which part).
- The caption is laid out for the real output size, so a wide sticker gets a wider text block.
- If the user reports that a non-square sticker was padded or rejected by WhatsApp, say so and
  offer `--fit contain` instead of switching silently.

## Big text versus covering the face

For a near-square close-up there is no layout that gives both a huge caption and a free face. What did not
work well: three large lines (covers mouth and nose), then shrinking the picture and
filling the frame with a blurred copy of the video. What worked: the picture
at full width and a **two-line caption at the bottom, over the chin and clothes**. Start there.
If they want bigger text, offer `--lines 3` and say it will cover more of the face. If they want
the face untouched, the caption has to get smaller or move (`--position top` for footage with
headroom).

## Troubleshooting

| Symptom | Try |
| --- | --- |
| Still looks like datamosh in WhatsApp | `--fps 10`, shorter clip, `--speed 1.25`, then the WebP imported through a sticker app, if the user accepts installing one |
| Looks slow | `--speed 1.5` (1.25 is already the default) |
| Blocky or noisy | keep the cleanup on; do not add dithering; the source may simply be low quality |
| Flash at the end of the loop | check `dark_frames` in `report.json`; the auto-cut should have handled it |
| Pasted as a photo, not a sticker (iPhone) | the file was not a GIF (PNG and WebP do this), or the GIF was copied from the screen instead of through Share > Copy; use the Copy button on the share screen |
| User wants a square sticker | `--fit contain` (black bars) or `--fit cover` (crop) |
| Caption clipped or too small | the script auto-fits; for long text use `--lines 3` or shorten it |
| WebP over 500 KB | the script lowers quality in steps; if it still fails, shorten the clip or lower `--fps` |

## Notes

- ffmpeg cannot decode animated WebP; use Pillow to inspect frames (the script does this).
- Run Python with `-I` when it reads files from a download folder, so nothing in that folder can
  shadow a module.
- Refer to people in a video only the way the user does. Do not name someone from their face.
- Reply in the user's language and keep the summary to a few sentences.