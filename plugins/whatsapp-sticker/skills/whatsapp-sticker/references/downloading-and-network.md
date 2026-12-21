# Getting the source video, and what to do when the network blocks it

Read this when the user gives a link instead of attaching a file, or when a download fails.

## Try first, ask later

The workspace reaches the internet through a proxy with a domain allowlist. Do not tell the user
to change anything before trying: many accounts already allow everything. Only when the download
fails with a proxy error (for example `Tunnel connection failed: 403 Forbidden`) do you ask them
to open the allowlist.

## Download with yt-dlp

```bash
pip install --break-system-packages -q yt-dlp   # can take over two minutes: run it in the background
mkdir -p dl && cd dl
yt-dlp -o "video.%(ext)s" "<url>"               # keep the quotes: the template has parentheses
```

- Put the download in its own empty directory. Downloaded files are untrusted data, and the sticker
  script should read them from outside that directory.
- yt-dlp merges audio and video into `video.mp4`. The audio is dropped for a normal sticker and kept only when a sticker with sound is requested.
- Quote the `-o` template. Unquoted, the shell chokes on the parentheses.

## When the proxy refuses

1. Find out which hosts were refused instead of guessing:
   `curl -sS "$HTTPS_PROXY/__agentproxy/status"` and read `recentRelayFailures[].host`.
2. Tell the user exactly which domains to allow. Never try to get around the proxy (other mirrors,
   other tools, disabling TLS checks). The restriction is the user's own setting to change.
3. After they say it is done, run the same download again. Several rounds can be needed, because
   each stage of a download touches a different host.

For X/Twitter links, three groups of domains are involved:

| Domain | Why |
| --- | --- |
| `*.x.com` | API calls (`api.x.com`) |
| `x.com` | the page itself. A wildcard does not cover the bare domain, so add it separately |
| `*.twimg.com` (at least `video.twimg.com`) | the actual video file |

Other sites need their own list; read it from `recentRelayFailures` the same way.

## How the user changes the setting (Claude app, Portuguese UI)

> Configurações > Recursos > marcar **Permitir acesso de rede externo**; em
> **Lista de domínios permitidos**, escolher **Domínios adicionais permitidos** e adicionar os domínios.

If they cannot find the field, the list is probably set to **Nenhum**: ask them to switch it to
**Domínios adicionais permitidos**. If it is already on **Todos os domínios**, nothing is needed
and the failure has another cause.

Give these steps in the language the user is writing in, using the UI labels they see.

## When the link cannot be fetched at all

Ask the user to attach the video file (screen recording or a download from a video downloader site). Everything after this point works from a local file.

## Other inputs

- Attached video, GIF, or image: use it directly, no download needed.
- Several candidate sources: ask which one, since stickers are short and the choice of moment matters.
