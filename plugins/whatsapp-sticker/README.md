# whatsapp-sticker

WhatsApp stickers made by Claude, with two ways to deliver them. The Karere MCP server (`karere-sticker`) is one of the delivery routes inside this plugin.

- **Phone:** the skill makes a GIF (iPhone) or a copy page (Android) and you paste it into WhatsApp. This is the default and the fallback.
- **Computer with Karere:** an MCP server sends the sticker to your own chat through the Karere client, with no copy and paste.

## Computer route

Requires Linux, the Karere client (Chromium based), Node 22.18 or newer, Python 3 with Pillow and ffmpeg.

Tools:

| Tool | Who calls it | What it does |
| --- | --- | --- |
| `karere_status` | Claude | Reports the state of Karere in text and, where the app supports panels, shows a panel with buttons. |
| `karere_restart` | Claude or the panel | Restarts Karere with the debugging port open. |
| `karere_close_port` | Claude or the panel | Restarts Karere normally, with the port closed. |
| `karere_refresh` | The panel only | Reads the state again. |
| `sticker_make` | Claude | Makes a sticker WebP with sticker metadata. Keeps the original proportions. With `audio: true` it also writes an Ogg Opus clip for a sticker with sound. |
| `sticker_send` | Claude | Sends a WebP to your own chat, optionally with sound (`audio_path`, `audio_seconds`). Has a dry run mode. |

### Safety

- The debugging port is opened only by `karere_restart` (or the panel button) and is meant to be closed again with `karere_close_port`. While it is open, any program on the computer can control your WhatsApp.
- `sticker_send` has no destination parameter. It checks the destination in separate layers: the account ids are read twice and must agree, the chat id must equal your own account id, groups and broadcasts are rejected, the send function is guarded again at the moment of sending, and the recipient of the sent message is audited afterwards. The guard has unit tests (`node --test server/test/guard.test.js`).
- Every send and dry run is logged to `~/.local/state/karere-sticker/audit.log` (ids are masked).
- It uses WhatsApp Web internals that can change at any time, and WhatsApp does not authorize third party tools. Use it at your own risk.

Optional environment variables: `KARERE_DEBUG_PORT` (default 9222) and `KARERE_BIN` (default `/usr/bin/karere`).

### Credits and license note

Sticker with sound follows the approach documented in [Shirtep/WA-audio-stickers](https://github.com/Shirtep/WA-audio-stickers) (the audio upload, the `stickerAudio` option and the EXIF audio hash). That project is licensed PolyForm Noncommercial 1.0.0, so keep this plugin non-commercial too.
