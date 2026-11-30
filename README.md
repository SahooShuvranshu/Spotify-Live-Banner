<div align="center">

<img src="Images/Spotify.svg" width="96" alt="Spotify Live Banner Logo" />

# 🎵 Spotify Live Banner

**Real-time, server-rendered SVG music status banners for your GitHub profile &amp; website.**  
Powered by **ListenBrainz (Free &amp; Keyless)**, **Spotify**, and **Last.fm**.

[![Live Preview](https://spotify-live-banner.vercel.app/?recently_playing=true&spin=false&blur=true&eq_color=rainbow&theme=glass)](https://spotify-live-banner.vercel.app/about)

<p>
  <a href="#-api-status--free-setup">API Status</a> •
  <a href="#-provider-comparison">Providers</a> •
  <a href="#-how-it-works">How It Works</a> •
  <a href="#-quick-start--deployment">Quick Start</a> •
  <a href="#-customization">Customization</a> •
  <a href="#-style-gallery">Gallery</a> •
  <a href="#-project-structure">Files</a>
</p>

<!-- Tech Stack & Providers -->
[![Python](https://img.shields.io/badge/Python-3.8+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org)
[![Flask](https://img.shields.io/badge/Flask-3.0+-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com)
[![Pillow](https://img.shields.io/badge/Pillow-Color%20Engine-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python-pillow.org)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white)](source/Dockerfile)
[![Vercel](https://img.shields.io/badge/Vercel-Serverless-000000?style=for-the-badge&logo=vercel&logoColor=white)](source/vercel.json)

[![ListenBrainz](https://img.shields.io/badge/ListenBrainz-Free%20%26%20Keyless-353070?style=for-the-badge&logo=musicbrainz&logoColor=white)](https://listenbrainz.org)
[![Spotify](https://img.shields.io/badge/Spotify-API-1DB954?style=for-the-badge&logo=spotify&logoColor=white)](https://developer.spotify.com/documentation/web-api/)
[![Last.fm](https://img.shields.io/badge/Last.fm-Pro%20API-D51007?style=for-the-badge&logo=lastdotfm&logoColor=white)](https://www.last.fm/api)

<!-- Project & Community Stats -->
[![Live Demo](https://img.shields.io/badge/Live%20Showcase-Open%20Builder-0070F3?style=for-the-badge&logo=vercel)](https://spotify-live-banner.vercel.app/about)
[![CI](https://img.shields.io/github/actions/workflow/status/SahooShuvranshu/Spotify-Live-Banner/ci.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/SahooShuvranshu/Spotify-Live-Banner/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-GPL--3.0-success?style=for-the-badge)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-Welcome-brightgreen?style=for-the-badge)](CONTRIBUTING.md)
[![Discord](https://img.shields.io/badge/Discord-Join%20Server-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/EdbUJHNv9J)

[![GitHub Stars](https://img.shields.io/github/stars/SahooShuvranshu/Spotify-Live-Banner?style=for-the-badge&color=FFD700&logo=star)](https://github.com/SahooShuvranshu/Spotify-Live-Banner/stargazers)
[![GitHub Forks](https://img.shields.io/github/forks/SahooShuvranshu/Spotify-Live-Banner?style=for-the-badge&color=E91E63&logo=git)](https://github.com/SahooShuvranshu/Spotify-Live-Banner/network/members)
[![GitHub Issues](https://img.shields.io/github/issues/SahooShuvranshu/Spotify-Live-Banner?style=for-the-badge&logo=issue&color=red)](https://github.com/SahooShuvranshu/Spotify-Live-Banner/issues)
[![Last Commit](https://img.shields.io/github/last-commit/SahooShuvranshu/Spotify-Live-Banner?style=for-the-badge&color=orange&logo=git)](https://github.com/SahooShuvranshu/Spotify-Live-Banner/commits/main)

</div>

---

<div align="center">
  <h3>Visitors 👀:</h3>
  <img src="https://count.getloli.com/@SpotifyLiveBanner?theme=3d-num&darkmode=1" alt="Visitor Counter" />
</div>

---

## ⚠️ API Status & Free Setup

> [!WARNING]
> **Important Changes to Spotify &amp; Last.fm:**
> - **Spotify** restricts free developer API access for many accounts and new applications.
> - **Last.fm** requires a paid **Last.fm Pro (\$4.99/mo)** subscription to create or use API keys starting **December 1, 2026**.

> [!TIP]
> **Recommended 100% Free Alternative — ListenBrainz:**  
> **[ListenBrainz](https://listenbrainz.org)** (by MetaBrainz) is completely **free, open-source, and requires NO API key** to read your listening activity. You can connect Spotify directly in ListenBrainz Settings, or scrobble from Spotify, Apple Music, YouTube Music, Plex, Jellyfin, Web Scrobbler, and Pano Scrobbler.

---

## ✨ Features

- **Pure Server-Side SVG** — Zero client-side JS; renders natively in GitHub Markdown with `1s` edge caching.
- **Multi-Provider Cascade (`provider=auto`)** — Automatically checks **Spotify → ListenBrainz → Last.fm**.
- **Automatic Cover Art Fallback** — Uses Cover Art Archive (`release_mbid`) and the keyless **iTunes Search API** when album art is missing.
- **Adaptive Theming** — Extracts dominant album colors via Pillow (`1×1` LANCZOS) for equalizer bars and glass/blur contrast.
- **Interactive Showcase (`/about`)** — Built-in live banner customizer with real-time preview and one-click URL copy.

---

## 🔀 Provider Comparison

| Provider | Cost | Credentials Required | `recently_playing` | Spotify Scan (`scan=true`) |
| :--- | :--- | :--- | :---: | :---: |
| **ListenBrainz** *(Recommended)* | **100% Free** | `LISTENBRAINZ_USERNAME` only | ✅ Yes | ❌ No |
| **Spotify Direct** | Free *(Restricted)* | `CLIENT_ID`, `CLIENT_SECRET`, `REFRESH_TOKEN` | ✅ Yes | ✅ Yes |
| **Last.fm** | **Pro (\$4.99/mo)** *(from Dec 1, 2026)* | `LASTFM_API_KEY`, `LASTFM_USERNAME` | ✅ Yes | ❌ No |

---

## ⚙️ How It Works

<div align="center">

```mermaid
flowchart TD
    A["GitHub README / Browser"] -->|"GET /?theme=glass&adaptive=true"| B["Flask Router (app/__init__.py)"]
    B --> C["Parse Query Args (ParsedArgs)"]
    C --> D{"Provider Cascade"}
    D -->|"1. If configured"| E["Spotify API"]
    D -->|"2. Free & Keyless"| F["ListenBrainz API"]
    D -->|"3. Pro Key"| G["Last.fm API"]
    E & F & G --> H["Normalize Track + Cover Art"]
    H -->|"Missing art?"| I["Cover Art Archive / iTunes API"]
    H & I --> J["Base64 Inline + Pillow Color (LRU Cache)"]
    J --> K["Render widget.html -> image/svg+xml"]
```

</div>

1. **Request & Parsing**: GitHub (or a browser) requests `/` with query options (`theme`, `provider`, `adaptive`, `blur`, `spin`, `eq_color`, `recently_playing`). `ParsedArgs` validates and normalizes every parameter.
2. **Provider Cascade**: In `provider=auto` mode, `get_track_with_provider()` checks **Spotify** → **ListenBrainz** → **Last.fm** and normalizes the track into a unified structure.
3. **Cover Art & Color Extraction**: `ImageLoader` fetches album art (falling back to **Cover Art Archive** or the keyless **iTunes Search API**), Base64-encodes it for self-contained SVG embedding, and uses **Pillow** (`1×1` LANCZOS) to extract the dominant color when `adaptive=true`. Both are cached in-memory (`OrderedDict`, 300s TTL, max 256 items).
4. **SVG Output**: Flask renders [widget.html](source/app/templates/widget.html) as a `495×160` SVG (`image/svg+xml`) with CSS animations and `Cache-Control: s-maxage=1`.

---

## 🧠 Architecture Mindmap

<div align="center">

```mermaid
mindmap
  root((Spotify Live Banner))
    Providers
      ListenBrainz (Free & Keyless)
      Spotify Direct (OAuth Refresh)
      Last.fm (Pro API Key)
    Image & Color Engine
      Cover Art Archive (MBID)
      iTunes Search API (Fallback)
      Pillow 1x1 Dominant Color
      LRU Base64 & Color Cache (300s)
    SVG Renderer
      495x160 foreignObject SVG
      Light / Dark / Glass Themes
      CSS Equalizer & Vinyl Spin
      Spotify Scannable Code
    Deployment
      Vercel Serverless
      Render & Railway
      Docker & Local Flask
```

</div>

---

## 🚀 Quick Start & Deployment

### 1. Configure a Provider

#### 🆓 Option A: ListenBrainz (Recommended — Free &amp; No API Key)
1. Create a free account at **[ListenBrainz](https://listenbrainz.org)**.
2. Connect Spotify in **ListenBrainz Settings → Music Services** (or use **Web Scrobbler** / **Pano Scrobbler**).
3. Set `LISTENBRAINZ_USERNAME=<your_username>` in your `.env` or cloud environment variables.

#### 🎵 Option B: Spotify Direct
1. Generate your refresh token using **[Spotify Refresh Token Generator](https://spotify-refresh-token-generator.onrender.com)**.
2. Set `CLIENT_ID`, `CLIENT_SECRET`, and `REFRESH_TOKEN`.

#### 📻 Option C: Last.fm (Requires Last.fm Pro from Dec 1, 2026)
1. Create an API key at **[Last.fm API](https://www.last.fm/api/account/create)**.
2. Set `LASTFM_API_KEY` and `LASTFM_USERNAME`.

---

### 2. Deploy to the Cloud

| Platform | Deploy | Config File |
| :--- | :--- | :--- |
| **Vercel** *(Recommended)* | [![Deploy to Vercel](https://img.shields.io/badge/Deploy%20to%20Vercel-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://vercel.com/new/clone?repository-url=https://github.com/SahooShuvranshu/Spotify-Live-Banner) | [source/vercel.json](source/vercel.json) |
| **Render** | [![Deploy to Render](https://img.shields.io/badge/Deploy%20to%20Render-46E3B7?style=for-the-badge&logo=render&logoColor=white)](https://render.com/deploy?repo=https://github.com/SahooShuvranshu/Spotify-Live-Banner) | [render.yaml](render.yaml) |
| **Railway** | [![Deploy on Railway](https://img.shields.io/badge/Deploy%20on%20Railway-0B0D0E?style=for-the-badge&logo=railway&logoColor=white)](https://railway.app/new/template?template=https%3A%2F%2Fgithub.com%2FSahooShuvranshu%2FSpotify-Live-Banner) | [railway.json](railway.json) |

<details>
<summary><b>🏠 Local Development &amp; Docker</b></summary>

#### Local Python Setup
```bash
git clone https://github.com/SahooShuvranshu/Spotify-Live-Banner.git
cd Spotify-Live-Banner

python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r source/requirements.txt

# Create source/.env with LISTENBRAINZ_USERNAME=your_username
DEV_SERVER=1 python source/main.py
```

#### Docker
```bash
docker build -t spotify-live-banner ./source
docker run -p 8080:8080 -e LISTENBRAINZ_USERNAME=your_username spotify-live-banner
```
</details>

---

## 🎨 Customization

Append query parameters to your banner URL (or use the interactive builder at `/about`):

| Parameter | Options | Default | Description |
| :--- | :--- | :--- | :--- |
| `provider` | `auto`, `listenbrainz`, `spotify`, `lastfm` | `auto` | Music data provider (`listenbrainz` is free &amp; keyless). |
| `source` | `auto`, `spotify`, `youtube`, `ytmusic`, `soundcloud`, `apple`, `listenbrainz`, `lastfm` | `auto` | Platform icon badge (auto-detected from ListenBrainz metadata). |
| `username` | `A-Za-z0-9._-` | env var | Optional ListenBrainz username override for shared servers. |
| `theme` | `light`, `dark`, `glass`, `apple`, `tokyo`, `catppuccin`, `retro` | `light` | Card surface &amp; text contrast theme. |
| `layout` | `card`, `compact`, `minimal` | `card` | Card geometry (`160px` card, `88px` compact strip, or `140px` minimal). |
| `eq_style` | `bars`, `wave`, `none` | `bars` | Equalizer visualizer style (bars, centered wave, or none). |
| `width` | `400`–`800` | `495` | Custom SVG card width in pixels. |
| `recently_playing` | `true`, `false` | `false` | Fall back to the last played track when idle. |
| `adaptive` | `true`, `false` | `false` | Tint equalizer &amp; glass background to match album art. |
| `blur` | `true`, `false` | `false` | Blurred album art background layer. |
| `spin` | `true`, `false` | `false` | Rotating vinyl record animation on cover art. |
| `eq_color` | `Hex` (e.g. `0000FF`), `rainbow` | `1ED760` | Equalizer bar color or animated spectrum. |
| `scan` | `true`, `false` | `false` | Embed Spotify Scannable code *(Spotify provider only)*. |

---

## 🎭 Style Gallery

<div align="center">

| Style | Preview |
| :--- | :--- |
| **Default (Light)**<br>`/` | ![Default](https://spotify-live-banner.vercel.app/) |
| **Midnight (Dark)**<br>`/?theme=dark` | ![Dark](https://spotify-live-banner.vercel.app/?theme=dark) |
| **Glassmorphism + Adaptive**<br>`/?theme=glass&adaptive=true` | ![Adaptive Glass](https://spotify-live-banner.vercel.app/?theme=glass&adaptive=true) |
| **Blur + Rainbow + Spin**<br>`/?blur=true&eq_color=rainbow&spin=true` | ![Blur Rainbow Spin](https://spotify-live-banner.vercel.app/?blur=true&eq_color=rainbow&spin=true) |

</div>

---

## 🛠️ Embed in Your GitHub Profile

Replace `https://your-url.com` with your deployed instance URL:

```markdown
[![Now Playing](https://your-url.com/?theme=glass&adaptive=true&recently_playing=true)](https://your-url.com/about)
```

---

## 📁 Project Structure

```text
Spotify-Live-Banner/
├── .github/
│   ├── FUNDING.yml                        # GitHub Sponsors config
│   └── workflows/ci.yml                   # Automated test & syntax CI workflow
├── docs/
│   ├── index.html                         # Static GitHub Pages showcase & URL builder
│   └── .nojekyll                          # Bypass Jekyll processing on GitHub Pages
├── Images/
│   └── Spotify.svg                        # Project logo
├── source/
│   ├── app/
│   │   ├── __init__.py                    # Flask app factory & routes (/, /about, /health, /favicon.ico)
│   │   ├── modules/
│   │   │   ├── base64.py                  # Loads static Base64 text assets
│   │   │   ├── colors.py                  # Brand hex constants & rainbow spectrum
│   │   │   ├── environment_variables.py   # Loads .env & provider credential checks
│   │   │   ├── functions.py               # API clients, caching, image/color & widget prep
│   │   │   ├── parsed_arguments.py        # Query parameter validation (ParsedArgs, THEME, PROVIDER)
│   │   │   └── paths.py                   # Root directory path resolution
│   │   ├── static/
│   │   │   └── base64/
│   │   │       ├── placeholder_image.txt
│   │   │       ├── placeholder_scan_code.txt
│   │   │       └── spotify_logo.txt
│   │   └── templates/
│   │       ├── about.html                 # Interactive showcase & URL builder (/about)
│   │       └── widget.html                # Dynamic SVG banner template (/)
│   ├── main.py                            # Local dev (Flask) & prod (Gunicorn) entrypoint
│   ├── .env.example                       # Environment variable template
│   ├── requirements.txt                   # Python dependencies (Flask, Pillow, requests, etc.)
│   ├── runtime.txt                        # Python runtime version
│   ├── Procfile                           # Heroku process command
│   ├── Dockerfile                         # Container build definition
│   ├── .dockerignore                      # Docker ignore rules
│   ├── .mypy.ini                          # Strict mypy type-checking config
│   └── vercel.json                        # Vercel serverless routing config
├── app.json                               # Heroku / container deployment manifest
├── railway.json                           # Railway deployment config
├── render.yaml                            # Render deployment config
├── requirements.txt                       # Root requirements reference
├── tests/
│   └── test_app.py                        # Unit & Flask integration test suite
├── CONTRIBUTING.md                        # Contribution guidelines
├── CODE_OF_CONDUCT.md                     # Community standards
├── SECURITY.md                            # Security & vulnerability policy
├── LICENSE                                # GPL-3.0 license
└── README.md                              # Project documentation
```

---

## 🌟 Star History

<div align="center">

<a href="https://www.star-history.com/?repos=SahooShuvranshu%2FSpotify-Live-Banner&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=SahooShuvranshu/Spotify-Live-Banner&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=SahooShuvranshu/Spotify-Live-Banner&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=SahooShuvranshu/Spotify-Live-Banner&type=date&legend=top-left" />
 </picture>
</a>

</div>

---

## 🤝 Community &amp; Support

- **Email**: [contact@sahooshuvranshu.is-a.dev](mailto:contact@sahooshuvranshu.is-a.dev)
- **Discord**: [Join Community Server](https://discord.gg/EdbUJHNv9J)
- **Issues**: [Report a Bug or Request a Feature](https://github.com/SahooShuvranshu/Spotify-Live-Banner/issues)
- **Contribute**: Read [CONTRIBUTING.md](CONTRIBUTING.md)

<div align="center">
  <p>&copy; 2026 SahooShuvranshu. Licensed under <a href="LICENSE">GPL-3.0</a>.</p>
  <p><i>Independent Open Source Project. Not affiliated with Spotify AB, ListenBrainz (MetaBrainz), or Last.fm.</i></p>
</div>
