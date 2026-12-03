import logging
import re
import threading
from base64 import b64decode, b64encode
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime
from hashlib import blake2b
from io import BytesIO
from time import sleep, time
from typing import Any, Generic, TypeVar
from urllib.parse import parse_qs, quote, urlparse

from app.modules.base64 import BASE_64
from app.modules.colors import COLORS
from app.modules.environment_variables import ENV_VARS
from app.modules.parsed_arguments import EQ_STYLE, LAYOUT, PROVIDER, SOURCE, ParsedArgs
from flask import render_template, request
from PIL import Image, UnidentifiedImageError
from requests import Response, Session
from requests.adapters import HTTPAdapter
from requests.exceptions import RequestException
from werkzeug.datastructures import MultiDict

SPOTIFY_TRACK_PATTERN = re.compile(r"(?:open\.spotify\.com/track/|spotify:track:)([A-Za-z0-9]{22})")
YT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")
TITLE_NOISE_PATTERN = re.compile(
    r"\s*[\(\[](?:official\s*(?:music\s*)?(?:video|audio|lyric(?:s)?(?:\s*video)?|visualizer)|"
    r"lyric(?:s)?(?:\s*video)?|visualizer|audio|hd|4k|hq|mv|live\s*(?:session|video)?)[\)\]]",
    re.IGNORECASE,
)

logger = logging.getLogger(__name__)

USER_AGENT = "Spotify-Live-Banner/1.0 (+https://github.com/SahooShuvranshu/Spotify-Live-Banner)"
LASTFM_PLACEHOLDER_HASH = "2a96cbd8b46e442fc41c2b86b821562f"

HTTP_TIMEOUT_SECONDS = 8
REQUEST_RETRIES = 2
RETRY_BACKOFF_SECONDS = 0.5
CACHE_TTL_SECONDS = 300
TRACK_CACHE_TTL_SECONDS = 10
ART_CACHE_TTL_SECONDS = 3600
CACHE_MAX_ITEMS = 256

T = TypeVar("T")


class TTLCache(Generic[T]):
    """Thread-safe bounded LRU cache with per-entry TTL."""

    def __init__(self, max_items: int, ttl_seconds: float) -> None:
        self._max_items = max_items
        self._ttl_seconds = ttl_seconds
        self._data: OrderedDict[str, tuple[float, T]] = OrderedDict()
        self._lock = threading.RLock()

    def get(self, key: str) -> T | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if time() > expires_at:
                self._data.pop(key, None)
                return None
            self._data.move_to_end(key)
            return value

    def set(self, key: str, value: T, ttl_seconds: float | None = None) -> None:
        ttl = self._ttl_seconds if ttl_seconds is None else ttl_seconds
        with self._lock:
            self._data[key] = (time() + ttl, value)
            self._data.move_to_end(key)
            while len(self._data) > self._max_items:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_THREAD_LOCAL = threading.local()


def get_http_session() -> Session:
    """Return a thread-local requests.Session with pooled HTTP adapters."""
    session: Session | None = getattr(_THREAD_LOCAL, "session", None)
    if session is None:
        session = Session()
        session.headers.update({"User-Agent": USER_AGENT})
        adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        _THREAD_LOCAL.session = session
    return session


# Kept for backwards-compatible monkeypatching in tests/external callers
HTTP_SESSION = get_http_session()

BASE64_CACHE: TTLCache[str] = TTLCache(CACHE_MAX_ITEMS, CACHE_TTL_SECONDS)
COLOR_CACHE: TTLCache[str] = TTLCache(CACHE_MAX_ITEMS, ART_CACHE_TTL_SECONDS)
TRACK_CACHE: TTLCache[tuple[dict[str, Any], str]] = TTLCache(CACHE_MAX_ITEMS, TRACK_CACHE_TTL_SECONDS)
ART_URL_CACHE: TTLCache[str] = TTLCache(CACHE_MAX_ITEMS, ART_CACHE_TTL_SECONDS)
SPOTIFY_TOKEN_CACHE: TTLCache[str] = TTLCache(64, 3600)


def get_cached_base64(cache_key: str) -> str | None:
    return BASE64_CACHE.get(cache_key)


def set_cached_base64(cache_key: str, value: str) -> None:
    BASE64_CACHE.set(cache_key, value)


def request_with_retry(request_fn: Callable[[], Response]) -> Response:
    last_error: RequestException | None = None
    for attempt in range(REQUEST_RETRIES):
        try:
            response = request_fn()
            response.raise_for_status()
            return response
        except RequestException as exc:
            last_error = exc
            if attempt < REQUEST_RETRIES - 1:
                sleep(RETRY_BACKOFF_SECONDS * (2**attempt))
            else:
                raise
    if last_error:
        raise last_error
    raise RuntimeError("Request failed without an error.")


def response_json_object(response: Response) -> dict[str, Any]:
    if response.status_code == 204 or not response.text.strip():
        return {}
    data = response.json()
    if not isinstance(data, dict):
        raise TypeError("Unexpected response payload.")
    return data


class SpotifyAPI:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token

    def get_token(self) -> str:
        """Get a new or cached access token."""
        cache_key = f"{self.client_id}:{self.refresh_token}"
        cached = SPOTIFY_TOKEN_CACHE.get(cache_key)
        if cached is not None:
            return cached

        response = request_with_retry(
            lambda: HTTP_SESSION.post(
                url="https://accounts.spotify.com/api/token",
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": self.refresh_token,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                },
                timeout=HTTP_TIMEOUT_SECONDS,
            )
        )
        token_data = response_json_object(response)
        access_token = token_data.get("access_token")
        if not isinstance(access_token, str):
            raise TypeError("Spotify access token missing.")
        expires_in = int(token_data.get("expires_in", 3600))
        SPOTIFY_TOKEN_CACHE.set(cache_key, access_token, ttl_seconds=max(60, expires_in - 60))
        return access_token

    def make_request(self, endpoint: str) -> dict[str, Any]:
        """Make a request to the specified Spotify endpoint."""
        token = self.get_token()
        response = request_with_retry(
            lambda: HTTP_SESSION.get(
                url=f"https://api.spotify.com/v1/{endpoint}",
                headers={"Authorization": f"Bearer {token}"},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
        )
        return {} if response.status_code == 204 else response_json_object(response)


class LastFMAPI:
    def __init__(self, api_key: str, username: str):
        self.api_key = api_key
        self.username = username

    def get_recent_tracks(self, limit: int = 1) -> dict[str, Any]:
        """Get the most recent tracks for the user."""
        params: dict[str, str] = {
            "method": "user.getrecenttracks",
            "user": self.username,
            "api_key": self.api_key,
            "format": "json",
            "limit": str(max(1, min(limit, 10))),
        }
        response = request_with_retry(
            lambda: HTTP_SESSION.get(
                url="https://ws.audioscrobbler.com/2.0/",
                params=params,
                timeout=HTTP_TIMEOUT_SECONDS,
            )
        )
        data = response_json_object(response)
        if "error" in data:
            raise RuntimeError(
                f"Last.fm API error {data.get('error')}: {data.get('message', 'Unknown error')}"
            )
        return data


class ListenBrainzAPI:
    BASE_URL = "https://api.listenbrainz.org/1"

    def __init__(self, username: str):
        self.username = username
        self._encoded_user = quote(username, safe="")

    def get_playing_now(self) -> dict[str, Any]:
        """Get the currently playing track from ListenBrainz."""
        response = request_with_retry(
            lambda: HTTP_SESSION.get(
                url=f"{self.BASE_URL}/user/{self._encoded_user}/playing-now",
                timeout=HTTP_TIMEOUT_SECONDS,
            )
        )
        try:
            return response_json_object(response)
        except ValueError:
            return {}

    def get_recent_listens(self, count: int = 1) -> dict[str, Any]:
        """Get the most recent listens from ListenBrainz."""
        response = request_with_retry(
            lambda: HTTP_SESSION.get(
                url=f"{self.BASE_URL}/user/{self._encoded_user}/listens",
                params={"count": str(max(1, min(count, 10)))},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
        )
        try:
            return response_json_object(response)
        except ValueError:
            return {}


class ImageLoader:
    @staticmethod
    def extract_dominant_color(image_data: bytes) -> str:
        """Extract the dominant color from image bytes."""
        try:
            img = Image.open(BytesIO(image_data))
            img.thumbnail((32, 32), resample=Image.Resampling.BILINEAR)
            img_small = img.resize((1, 1), resample=Image.Resampling.BILINEAR)
            res = img_small.getpixel((0, 0))

            if isinstance(res, int):  # Grayscale
                return f"{res:02x}{res:02x}{res:02x}"
            if isinstance(res, tuple) and len(res) >= 3:
                r, g, b = res[:3]
                return f"{r:02x}{g:02x}{b:02x}"
            return COLORS.SPOTIFY_GREEN
        except (OSError, UnidentifiedImageError, ValueError):
            return COLORS.SPOTIFY_GREEN

    @staticmethod
    def load_base_64_image_from_url(image_url: str) -> str:
        """Get the Base64 encoded image from url."""
        cache_key = f"image:{image_url}"
        cached = get_cached_base64(cache_key)
        if cached:
            return cached
        response = request_with_retry(
            lambda: HTTP_SESSION.get(image_url, timeout=HTTP_TIMEOUT_SECONDS)
        )
        encoded = b64encode(response.content).decode("ascii")
        set_cached_base64(cache_key, encoded)

        # Pre-cache color while we have the content
        if COLOR_CACHE.get(image_url) is None:
            COLOR_CACHE.set(image_url, ImageLoader.extract_dominant_color(response.content))

        return encoded

    @staticmethod
    def get_color_from_url(image_url: str) -> str:
        """Get the dominant color from an image url."""
        cached = COLOR_CACHE.get(image_url)
        if cached is not None:
            return cached

        cached_b64 = get_cached_base64(f"image:{image_url}")
        if cached_b64 is not None:
            try:
                color = ImageLoader.extract_dominant_color(b64decode(cached_b64))
            except (ValueError, OSError):
                color = COLORS.SPOTIFY_GREEN
            COLOR_CACHE.set(image_url, color)
            return color

        # If not cached, we need to fetch it
        try:
            response = request_with_retry(
                lambda: HTTP_SESSION.get(image_url, timeout=HTTP_TIMEOUT_SECONDS)
            )
            color = ImageLoader.extract_dominant_color(response.content)
            COLOR_CACHE.set(image_url, color)
            return color
        except RequestException:
            COLOR_CACHE.set(image_url, COLORS.SPOTIFY_GREEN, ttl_seconds=60)
            return COLORS.SPOTIFY_GREEN


class WidgetGenerator:
    @staticmethod
    def generate_eq_bars_html(
        bar_count: int,
        eq_color: str,
        is_playing: bool = True,
        seed: str = "",
        eq_style: EQ_STYLE = EQ_STYLE.BARS,
        layout: LAYOUT = LAYOUT.CARD,
    ) -> str:
        """Build the HTML/CSS snippets for the equalizer bars to be injected."""
        if eq_style == EQ_STYLE.NONE or bar_count <= 0:
            return ""
        css: str = ""
        if eq_color == "rainbow":
            css += ".bar-container { animation: rainbow 2.5s linear infinite; }"
        if eq_style == EQ_STYLE.WAVE:
            bar_height = 22 if layout == LAYOUT.COMPACT else 26
            bar_width = "width: 7px;" if layout == LAYOUT.COMPACT else "width: 16px;"
            css += (
                f".bar {{ transform-origin: center; border-radius: 999px; "
                f"height: {bar_height}px; {bar_width} }}"
            )
        elif layout == LAYOUT.COMPACT:
            css += ".bar { height: 22px; width: 7px; }"
        digest = blake2b(seed.encode("utf-8"), digest_size=16).digest()
        spectrum_last = len(COLORS.SPECTRUM) - 1
        for i in range(bar_count):
            duration: int = 500 + (digest[i % len(digest)] % 251)
            spectrum_idx = round(i * spectrum_last / max(1, bar_count - 1))
            background_color: str = (
                COLORS.SPECTRUM[spectrum_idx] if eq_color == "rainbow" else eq_color
            )
            if is_playing:
                animation_style = f"animation-duration: {duration}ms;"
            elif eq_style == EQ_STYLE.WAVE:
                animation_style = "animation: none !important; transform: scaleY(0.25); opacity: 0.7;"
            else:
                animation_style = "animation: none !important; transform: scaleY(0.5); opacity: 1;"

            css += f""".bar:nth-child({i + 1}) {{
                {animation_style}
                background: #{background_color};
            }}"""
        bar_html: str = "<div class='bar'></div>"
        eq_bars_html: str = "".join([bar_html for _ in range(bar_count)])
        return f"""
            {eq_bars_html}
            <style>{css}</style>
        """


def parse_request_args(request_args: MultiDict[str, str]) -> ParsedArgs:
    """Parse the request args into a ParsedArgs object."""
    parsed_request_args: dict[str, Any] = ParsedArgs.parse_request_args(request_args)
    return ParsedArgs(**parsed_request_args)

def clean_track_title(title: str, artist: str = "") -> str:
    """Strip common YouTube/video suffixes and redundant 'Artist - ' prefixes."""
    cleaned = title.strip()
    if artist:
        prefix = f"{artist.strip()} - "
        if cleaned.lower().startswith(prefix.lower()) and len(cleaned) > len(prefix):
            cleaned = cleaned[len(prefix):].strip()
    cleaned = TITLE_NOISE_PATTERN.sub("", cleaned)
    return " ".join(cleaned.split()) or title


def _parse_iso_timestamp(value: Any) -> int:
    """Parse an ISO-8601 timestamp string into Unix seconds, returning 0 on failure."""
    if not isinstance(value, str) or not value:
        return 0
    try:
        return int(datetime.fromisoformat(value).timestamp())
    except ValueError:
        return 0


def get_spotify_track(spotify_api: SpotifyAPI, recently_playing: bool = False) -> dict[str, Any] | None:
    """Get the currently playing track from Spotify, with optional fallback to recently played."""
    now_playing: dict[str, Any] = spotify_api.make_request(
        "me/player/currently-playing"
    )
    
    now_playing_track = now_playing.get("item")
    is_active = now_playing.get("is_playing", False)

    # If something is playing, return it
    if isinstance(now_playing_track, dict) and is_active:
        progress_ms = now_playing.get("progress_ms")
        return {
            **now_playing_track,
            "is_live": True,
            "played_at": int(time()),
            "progress_ms": int(progress_ms) if isinstance(progress_ms, (int, float)) else 0,
        }

    # If nothing is playing and we don't want history, return None (Not Listening)
    if not recently_playing:
        return None

    # Fallback to recently played if requested
    recently_played: dict[str, Any] = spotify_api.make_request(
        "me/player/recently-played?limit=1"
    )
    items: list[dict[str, Any]] = recently_played.get("items", [])
    if not items:
        return None

    # Strictly return the track dictionary or None
    track_item = items[0].get("track")
    if isinstance(track_item, dict):
        return {
            **track_item,
            "is_live": False,
            "played_at": _parse_iso_timestamp(items[0].get("played_at")),
            "progress_ms": 0,
        }
    return None


def normalize_lastfm_track(track: dict[str, Any]) -> dict[str, Any]:
    """Normalize Last.fm track data to a Spotify-like shape."""
    artist_data = track.get("artist", {})
    artist_name = ""
    if isinstance(artist_data, dict):
        artist_name = artist_data.get("#text") or artist_data.get("name") or ""
    elif isinstance(artist_data, str):
        artist_name = artist_data

    image_url = ""
    images: list[dict[str, str]] = track.get("image", [])
    if isinstance(images, list):
        for image in reversed(images):
            candidate = image.get("#text", "")
            if candidate and LASTFM_PLACEHOLDER_HASH not in candidate:
                image_url = candidate
                break

    album_images = []
    if image_url:
        album_images = [{"url": image_url}, {"url": image_url}, {"url": image_url}]

    date_info = track.get("date")
    uts_raw = date_info.get("uts") if isinstance(date_info, dict) else 0
    try:
        played_at = int(uts_raw or 0)
    except (TypeError, ValueError):
        played_at = 0

    return {
        "name": track.get("name", "No Track Playing"),
        "artists": [{"name": artist_name or "Last.fm"}],
        "album": {"images": album_images},
        "id": None,
        "uri": None,
        "external_urls": {"lastfm": track.get("url")},
        "played_at": played_at,
        "duration_ms": 0,
        "progress_ms": 0,
    }


def get_lastfm_track(lastfm_api: LastFMAPI, recently_playing: bool = False) -> dict[str, Any] | None:
    """Get the track from Last.fm, optionally falling back to the most recent one."""
    data = lastfm_api.get_recent_tracks()
    tracks = data.get("recenttracks", {}).get("track", [])
    if isinstance(tracks, dict):
        tracks = [tracks]
    if not tracks:
        return None

    first_track = tracks[0]
    # Check if the track is currently playing
    is_now_playing = first_track.get("@attr", {}).get("nowplaying") == "true"
    if not is_now_playing and not recently_playing:
        return None

    normalized = normalize_lastfm_track(first_track)
    normalized["is_live"] = is_now_playing
    return normalized


def get_itunes_cover_art(artist: str, track_name: str) -> str:
    """Fetch album art URL from the free, keyless iTunes Search API (cached)."""
    cleaned_track = clean_track_title(track_name, artist)
    if not artist and not cleaned_track:
        return ""
    cache_key = f"itunes:{artist.lower()}:{cleaned_track.lower()}"
    cached = ART_URL_CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        response = HTTP_SESSION.get(
            url="https://itunes.apple.com/search",
            params={"term": f"{artist} {cleaned_track}".strip(), "entity": "song", "limit": "1"},
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        results = response_json_object(response).get("results", [])
        if results and isinstance(results[0], dict):
            art_url = results[0].get("artworkUrl100", "")
            if isinstance(art_url, str) and art_url:
                hd_url = art_url.replace("100x100bb", "600x600bb")
                ART_URL_CACHE.set(cache_key, hd_url)
                return hd_url
    except (RequestException, ValueError):
        return ""
    return ""


def get_deezer_cover_art(artist: str, track_name: str) -> str:
    """Fetch album art URL from the free, keyless Deezer Search API (cached)."""
    cleaned_track = clean_track_title(track_name, artist)
    if not artist and not cleaned_track:
        return ""
    cache_key = f"deezer:{artist.lower()}:{cleaned_track.lower()}"
    cached = ART_URL_CACHE.get(cache_key)
    if cached is not None:
        return cached
    query = f'artist:"{artist}" track:"{cleaned_track}"' if artist and cleaned_track else f"{artist} {cleaned_track}".strip()
    try:
        response = HTTP_SESSION.get(
            url="https://api.deezer.com/search",
            params={"q": query, "limit": "1"},
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        results = response_json_object(response).get("data", [])
        if results and isinstance(results[0], dict):
            album = results[0].get("album") or {}
            if isinstance(album, dict):
                art_url = album.get("cover_big") or album.get("cover_medium") or album.get("cover") or ""
                if isinstance(art_url, str) and art_url.startswith("https://"):
                    ART_URL_CACHE.set(cache_key, art_url)
                    return art_url
    except (RequestException, ValueError, TypeError):
        return ""
    return ""


def get_spotify_oembed_cover_art(spotify_track_id: str) -> str:
    """Fetch Spotify track artwork URL via public keyless oEmbed endpoint (cached)."""
    if not spotify_track_id:
        return ""
    cache_key = f"sp_oembed:{spotify_track_id}"
    cached = ART_URL_CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        response = HTTP_SESSION.get(
            url="https://open.spotify.com/oembed",
            params={"url": f"https://open.spotify.com/track/{spotify_track_id}"},
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        thumb = response_json_object(response).get("thumbnail_url", "")
        if isinstance(thumb, str) and thumb.startswith("https://"):
            ART_URL_CACHE.set(cache_key, thumb)
            return thumb
    except (RequestException, ValueError, TypeError):
        return ""
    return ""


def extract_youtube_video_id(origin_url: str) -> str:
    """Extract a YouTube video ID from standard, short, or YT Music URLs."""
    if not origin_url:
        return ""
    parsed = urlparse(origin_url)
    host = parsed.netloc.lower()
    if "youtu.be" in host:
        candidate = parsed.path.strip("/").split("/")[0]
        return candidate if YT_ID_PATTERN.match(candidate) else ""
    if "youtube.com" in host:
        if parsed.path == "/watch":
            vid = parse_qs(parsed.query).get("v", [""])[0]
            return vid if YT_ID_PATTERN.match(vid) else ""
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live"}:
            return parts[1] if YT_ID_PATTERN.match(parts[1]) else ""
    return ""


def get_soundcloud_cover_art(origin_url: str) -> str:
    """Fetch SoundCloud track artwork URL via public keyless oEmbed endpoint (cached)."""
    if not origin_url or "soundcloud.com" not in origin_url.lower():
        return ""
    cache_key = f"sc:{origin_url}"
    cached = ART_URL_CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        response = HTTP_SESSION.get(
            url="https://soundcloud.com/oembed",
            params={"format": "json", "url": origin_url},
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        thumb = response_json_object(response).get("thumbnail_url", "")
        if isinstance(thumb, str) and thumb.startswith("https://"):
            ART_URL_CACHE.set(cache_key, thumb)
            return thumb
    except (RequestException, ValueError, TypeError):
        return ""
    return ""


def detect_music_source(origin_url: str, music_service: str, default_source: str) -> str:
    """Detect the upstream music platform from ListenBrainz metadata."""
    combined = f"{origin_url} {music_service}".lower()
    if "ymusic" in combined:
        return "ymusic"
    if "nuclear" in combined:
        return "nuclear"
    if "music.youtube.com" in combined or "ytmusic" in combined or "youtube music" in combined:
        return "ytmusic"
    if "youtube.com" in combined or "youtu.be" in combined or "youtube" in combined:
        return "youtube"
    if "soundcloud.com" in combined or "soundcloud" in combined:
        return "soundcloud"
    if "apple.com" in combined or "apple music" in combined or "itunes" in combined:
        return "apple"
    if "spotify.com" in combined or "spotify" in combined:
        return "spotify"
    return default_source


def normalize_listenbrainz_track(listen: dict[str, Any], is_live: bool = False) -> dict[str, Any]:
    """Normalize ListenBrainz listen data to a Spotify-like shape."""
    metadata = listen.get("track_metadata") or {}
    if not isinstance(metadata, dict):
        metadata = {}
    track_name = str(metadata.get("track_name") or "No Track Playing")
    artist_name = str(metadata.get("artist_name") or "ListenBrainz")

    additional_info = metadata.get("additional_info") or {}
    if not isinstance(additional_info, dict):
        additional_info = {}
    mbid_mapping = metadata.get("mbid_mapping") or {}
    if not isinstance(mbid_mapping, dict):
        mbid_mapping = {}

    origin_url = str(additional_info.get("origin_url") or "")
    music_service = str(
        additional_info.get("music_service_name") or additional_info.get("music_service") or ""
    )
    detected_source = detect_music_source(origin_url, music_service, "listenbrainz")

    release_mbid = (
        mbid_mapping.get("caa_release_mbid")
        or additional_info.get("release_mbid")
        or mbid_mapping.get("release_mbid")
    )
    release_group_mbid = mbid_mapping.get("release_group_mbid")
    spotify_raw = str(additional_info.get("spotify_id") or origin_url)
    sp_match = SPOTIFY_TRACK_PATTERN.search(spotify_raw)
    spotify_track_id = sp_match.group(1) if sp_match else None
    spotify_uri = f"spotify:track:{spotify_track_id}" if spotify_track_id else None

    image_url = ""
    if release_mbid:
        image_url = f"https://coverartarchive.org/release/{release_mbid}/front-250"
    if not image_url and release_group_mbid:
        image_url = f"https://coverartarchive.org/release-group/{release_group_mbid}/front-250"
    if not image_url:
        yt_id = extract_youtube_video_id(origin_url)
        if yt_id:
            image_url = f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg"
    if not image_url and detected_source == "soundcloud":
        image_url = get_soundcloud_cover_art(origin_url)
    if not image_url and spotify_track_id:
        image_url = get_spotify_oembed_cover_art(spotify_track_id)
    if not image_url:
        image_url = get_itunes_cover_art(artist_name, track_name)
    if not image_url:
        image_url = get_deezer_cover_art(artist_name, track_name)

    album_images = [{"url": image_url}] * 3 if image_url else []
    raw_listened_at = listen.get("listened_at")
    try:
        played_at = int(raw_listened_at or 0)
    except (TypeError, ValueError):
        played_at = 0
    if is_live and played_at <= 0:
        played_at = int(time())
    raw_duration = additional_info.get("duration_ms") or (
        int(additional_info["duration"]) * 1000
        if isinstance(additional_info.get("duration"), (int, float))
        else 0
    )
    try:
        duration_ms = max(0, int(raw_duration or 0))
    except (TypeError, ValueError):
        duration_ms = 0
    progress_ms = 0
    if is_live and duration_ms > 0 and played_at > 0:
        progress_ms = min(duration_ms, max(0, int((time() - played_at) * 1000)))

    return {
        "name": track_name,
        "artists": [{"name": artist_name}],
        "album": {"images": album_images},
        "id": spotify_track_id,
        "uri": spotify_uri,
        "external_urls": {"origin": origin_url} if origin_url else {},
        "detected_source": detected_source,
        "is_live": is_live,
        "played_at": played_at,
        "duration_ms": duration_ms,
        "progress_ms": progress_ms,
    }


def get_listenbrainz_track(
    lb_api: ListenBrainzAPI, recently_playing: bool = False
) -> dict[str, Any] | None:
    """Get the currently playing or most recent track from ListenBrainz."""
    now_data = lb_api.get_playing_now()
    now_listens = now_data.get("payload", {}).get("listens", [])
    if now_listens and isinstance(now_listens[0], dict):
        return normalize_listenbrainz_track(now_listens[0], is_live=True)

    if not recently_playing:
        return None

    recent_data = lb_api.get_recent_listens()
    recent_listens = recent_data.get("payload", {}).get("listens", [])
    if recent_listens and isinstance(recent_listens[0], dict):
        return normalize_listenbrainz_track(recent_listens[0], is_live=False)

    return None


def get_track_with_provider(
    provider: PROVIDER,
    recently_playing: bool = False,
    username: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Get a track from Spotify, ListenBrainz, or Last.fm (with short-TTL cache)."""
    cache_key = f"{provider.value}:{recently_playing}:{username or ''}"
    cached = TRACK_CACHE.get(cache_key)
    if cached is not None:
        return cached

    result = _fetch_track_with_provider(provider, recently_playing, username)
    TRACK_CACHE.set(cache_key, result)
    return result


def _fetch_track_with_provider(
    provider: PROVIDER,
    recently_playing: bool = False,
    username: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Fetch a track from Spotify, ListenBrainz, or Last.fm."""
    spotify_error: Exception | None = None
    listenbrainz_error: Exception | None = None
    lastfm_error: Exception | None = None
    succeeded_provider: str | None = None
    lb_username = username or ENV_VARS.LISTENBRAINZ_USERNAME

    if provider == PROVIDER.SPOTIFY:
        if not ENV_VARS.has_spotify():
            raise OSError("Missing Spotify credentials.")
        spotify_api = SpotifyAPI(
            client_id=ENV_VARS.CLIENT_ID or "",
            client_secret=ENV_VARS.CLIENT_SECRET or "",
            refresh_token=ENV_VARS.REFRESH_TOKEN or "",
        )
        spotify_track = get_spotify_track(spotify_api, recently_playing)
        return (spotify_track or {}), "spotify"

    if provider == PROVIDER.LISTENBRAINZ:
        if not lb_username:
            raise OSError("Missing ListenBrainz username.")
        lb_api = ListenBrainzAPI(username=lb_username)
        track = get_listenbrainz_track(lb_api, recently_playing)
        return (track or {}), "listenbrainz"

    if provider == PROVIDER.LASTFM:
        if not ENV_VARS.has_lastfm():
            raise OSError("Missing Last.fm credentials.")
        lastfm_api = LastFMAPI(
            api_key=ENV_VARS.LASTFM_API_KEY or "",
            username=ENV_VARS.LASTFM_USERNAME or "",
        )
        track = get_lastfm_track(lastfm_api, recently_playing)
        return (track or {}), "lastfm"

    if username and not ENV_VARS.has_spotify():
        try:
            lb_api = ListenBrainzAPI(username=username)
            lb_track = get_listenbrainz_track(lb_api, recently_playing)
            return (lb_track or {}), "listenbrainz"
        except (RequestException, RuntimeError) as exc:
            listenbrainz_error = exc

    def _collect_configured(
        include_recent: bool, stop_on_first: bool = False
    ) -> list[tuple[dict[str, Any], str]]:
        nonlocal spotify_error, listenbrainz_error, lastfm_error, succeeded_provider
        matches: list[tuple[dict[str, Any], str]] = []
        if ENV_VARS.has_spotify():
            try:
                spotify_api = SpotifyAPI(
                    client_id=ENV_VARS.CLIENT_ID or "",
                    client_secret=ENV_VARS.CLIENT_SECRET or "",
                    refresh_token=ENV_VARS.REFRESH_TOKEN or "",
                )
                spotify_track = get_spotify_track(spotify_api, include_recent)
                if spotify_track:
                    matches.append((spotify_track, "spotify"))
                    if stop_on_first:
                        return matches
                else:
                    succeeded_provider = succeeded_provider or "spotify"
            except RequestException as exc:
                spotify_error = exc

        if lb_username:
            try:
                lb_api = ListenBrainzAPI(username=lb_username)
                lb_track = get_listenbrainz_track(lb_api, include_recent)
                if lb_track:
                    matches.append((lb_track, "listenbrainz"))
                    if stop_on_first:
                        return matches
                else:
                    succeeded_provider = succeeded_provider or "listenbrainz"
            except (RequestException, RuntimeError) as exc:
                listenbrainz_error = exc

        if ENV_VARS.has_lastfm():
            try:
                lastfm_api = LastFMAPI(
                    api_key=ENV_VARS.LASTFM_API_KEY or "",
                    username=ENV_VARS.LASTFM_USERNAME or "",
                )
                lastfm_track = get_lastfm_track(lastfm_api, include_recent)
                if lastfm_track:
                    matches.append((lastfm_track, "lastfm"))
                    if stop_on_first:
                        return matches
                else:
                    succeeded_provider = succeeded_provider or "lastfm"
            except (RequestException, RuntimeError) as exc:
                lastfm_error = exc

        return matches

    # Pass 1: prefer any provider that is actively playing right now.
    live_matches = _collect_configured(include_recent=False, stop_on_first=True)
    if live_matches:
        return live_matches[0]

    # Pass 2: if nothing is live anywhere, pick the most recently played track across all providers.
    if recently_playing:
        recent_matches = _collect_configured(include_recent=True)
        if recent_matches:
            return max(
                recent_matches,
                key=lambda item: int(item[0].get("played_at") or 0),
            )

    if succeeded_provider is not None:
        return {}, succeeded_provider

    if spotify_error or listenbrainz_error or lastfm_error:
        raise RuntimeError("Unable to fetch track from Spotify, ListenBrainz, or Last.fm.")

    raise OSError(
        "Missing credentials: set Spotify, ListenBrainz, or Last.fm environment variables."
    )


def get_base_64_track_image_with_url(
    track: dict[str, Any], is_playing: bool = True
) -> tuple[str, str | None]:
    """Get Base64 track artwork and the resolved URL used (with iTunes/placeholder fallback)."""
    album = track.get("album")
    images = album.get("images", []) if isinstance(album, dict) else []
    if images and is_playing:
        first_img = images[min(1, len(images) - 1)]
        album_image_url: str = first_img.get("url", "") if isinstance(first_img, dict) else ""
        if not album_image_url:
            return BASE_64.PLACEHOLDER_IMAGE, None
        try:
            return ImageLoader.load_base_64_image_from_url(album_image_url), album_image_url
        except (RequestException, OSError, ValueError, RuntimeError) as exc:
            logger.debug("Primary track cover fetch failed (%s): %s", album_image_url, exc)
            track_name = str(track.get("name") or "")
            artists = track.get("artists") or []
            artist_name = str(artists[0].get("name") or "") if artists and isinstance(artists[0], dict) else ""
            spotify_track_id = str(track.get("id") or "")
            fallback_urls = []
            if spotify_track_id:
                fallback_urls.append(get_spotify_oembed_cover_art(spotify_track_id))
            fallback_urls.append(get_itunes_cover_art(artist_name, track_name))
            fallback_urls.append(get_deezer_cover_art(artist_name, track_name))
            for fallback_url in fallback_urls:
                if not fallback_url or fallback_url == album_image_url:
                    continue
                try:
                    return ImageLoader.load_base_64_image_from_url(fallback_url), fallback_url
                except (RequestException, OSError, ValueError, RuntimeError) as fallback_exc:
                    logger.debug("Fallback cover fetch failed (%s): %s", fallback_url, fallback_exc)
            return BASE_64.PLACEHOLDER_IMAGE, None
    return BASE_64.SPOTIFY_LOGO, None


def get_base_64_track_image(track: dict[str, Any], is_playing: bool = True) -> str:
    """Get the Base64 encoded image from a track, falling back to iTunes or placeholder."""
    encoded, _ = get_base_64_track_image_with_url(track, is_playing=is_playing)
    return encoded


def get_base_64_scan_code(spotify_uri: str, background: str, foreground: str) -> str:
    """Get the track (scan) code for a song in Base64."""
    try:
        scan_code_url = f"https://scannables.scdn.co/uri/plain/png/{background}/{foreground}/500/{spotify_uri}"
        return ImageLoader.load_base_64_image_from_url(scan_code_url)
    except RequestException:
        return BASE_64.PLACEHOLDER_SCAN_CODE


def prepare_widget_template_variables(
    parsed_args: ParsedArgs, track: dict[str, Any], provider: str
) -> dict[str, Any]:
    # Handle case where no track data is available
    is_playing = bool(track)
    if not track:
        track = {
            "name": "Not Listening Anything",
            "artists": [{"name": {"spotify": "Spotify", "listenbrainz": "ListenBrainz"}.get(provider, "Last.fm")}],
            "uri": "spotify:track:default",
            "album": {"images": []}
        }

    track_name = str(track.get("name") or "Unknown Track")
    artists = track.get("artists") or []
    first_artist = artists[0] if artists and isinstance(artists[0], dict) else {}
    track_artist = str(first_artist.get("name") or "Unknown Artist")
    if parsed_args.clean_title and is_playing:
        track_name = clean_track_title(track_name, track_artist)
    base_64_track_image, resolved_image_url = get_base_64_track_image_with_url(
        track, is_playing=is_playing
    )

    # Extract dynamic color if adaptive is true using the already-loaded image
    eq_color = parsed_args.eq_color
    dominant_color = None
    if parsed_args.adaptive and is_playing and resolved_image_url:
        dominant_color = COLOR_CACHE.get(resolved_image_url)
        if dominant_color is None:
            try:
                dominant_color = ImageLoader.extract_dominant_color(
                    b64decode(base_64_track_image)
                )
            except (ValueError, OSError):
                dominant_color = COLORS.SPOTIFY_GREEN
            COLOR_CACHE.set(resolved_image_url, dominant_color)
        if eq_color != "rainbow":
            eq_color = dominant_color

    eq_bars_html = WidgetGenerator.generate_eq_bars_html(
        parsed_args.bar_count,
        eq_color,
        is_playing=is_playing,
        seed=f"{track_name}:{track_artist}",
        eq_style=parsed_args.eq_style,
        layout=parsed_args.layout,
    )
    source_name = (
        parsed_args.source.value
        if parsed_args.source != SOURCE.AUTO
        else str(track.get("detected_source") or provider)
    )
    is_live = bool(track.get("is_live", provider == "spotify" and is_playing))
    spotify_uri = track.get("uri") if isinstance(track.get("uri"), str) else None
    if parsed_args.scan and spotify_uri and is_playing:
        base_64_scan_code = get_base_64_scan_code(
            spotify_uri,
            parsed_args.scan_color_background,
            parsed_args.scan_color_foreground,
        )
    else:
        base_64_scan_code = ""
    spin = parsed_args.spin if is_playing else False
    logo = BASE_64.SPOTIFY_LOGO
    
    # Text Color and Background Logic
    title_color = parsed_args.title_color
    subtitle_color = parsed_args.subtitle_color
    background_color = parsed_args.main_background_color

    # If we have an adaptive background (Glass + Adaptive OR Blur), calculate contrast
    if dominant_color and (parsed_args.theme.value == "glass" or parsed_args.blur):
        r = int(dominant_color[0:2], 16)
        g = int(dominant_color[2:4], 16)
        b = int(dominant_color[4:6], 16)

        # Update background if in glass theme
        if parsed_args.theme.value == "glass":
            background_color = f"rgba({r}, {g}, {b}, 0.5)"

        # Perceived brightness formula
        brightness = (r * 299 + g * 587 + b * 114) / 1000
        if brightness > 140:  # Light background -> Dark text
            title_color = COLORS.BLACK
            subtitle_color = "rgba(0, 0, 0, 0.7)"
        else:  # Dark background -> Light text
            title_color = COLORS.WHITE
            subtitle_color = "rgba(255, 255, 255, 0.7)"
    elif parsed_args.blur:
        title_color = COLORS.WHITE
        subtitle_color = "rgba(255, 255, 255, 0.75)"
    
    # Final Color Formatting for CSS
    if len(title_color) == 6 and not any(c in title_color for c in "(#,"):
        title_color = f"#{title_color}"
        
    if len(subtitle_color) == 6 and not any(c in subtitle_color for c in "(#,"):
        subtitle_color = f"#{subtitle_color}"
        
    if len(background_color) == 6 and not any(c in background_color for c in "(#,"):
        background_color = f"#{background_color}"

    duration_ms = int(track.get("duration_ms") or 0) if isinstance(track.get("duration_ms"), (int, float)) else 0
    progress_ms = int(track.get("progress_ms") or 0) if isinstance(track.get("progress_ms"), (int, float)) else 0
    show_progress = bool(parsed_args.progress and is_playing and duration_ms > 0)
    if show_progress:
        raw_pct = (progress_ms / duration_ms) * 100.0 if is_live else 100.0
        progress_pct = round(min(100.0, max(2.0, raw_pct)), 1)
    else:
        progress_pct = 0.0

    progress_color = (
        f"#{eq_color}" if eq_color != "rainbow" and not eq_color.startswith("#") else "#1ED760"
    )

    return {
        "eq_bars_html": eq_bars_html,
        "track_name": track_name,
        "track_artist": track_artist,
        "base_64_track_image": base_64_track_image,
        "base_64_scan_code": base_64_scan_code,
        "is_playing": is_playing,
        "is_live": is_live,
        "spin": spin,
        "blur": parsed_args.blur,
        "show_progress": show_progress,
        "progress_pct": progress_pct,
        "progress_color": progress_color,
        "logo": logo,
        "provider": provider,
        "source_name": source_name,
        "layout": parsed_args.layout.value,
        "eq_style": parsed_args.eq_style.value,
        "width": parsed_args.width,
        "height": parsed_args.widget_height,
        "title_color": title_color,
        "subtitle_color": subtitle_color,
        "background_color": background_color,
        "theme": parsed_args.theme.value,
        "history_items": [],
    }


def _extract_track_summary(
    item: dict[str, Any], default_source: str, clean_titles: bool = False
) -> dict[str, Any]:
    """Extract compact display fields for a single history row."""
    name = str(item.get("name") or "Unknown Track")
    artists = item.get("artists") or []
    first_artist = artists[0] if artists and isinstance(artists[0], dict) else {}
    artist = str(first_artist.get("name") or "Unknown Artist")
    if clean_titles:
        name = clean_track_title(name, artist)
    return {
        "name": name,
        "artist": artist,
        "is_live": bool(item.get("is_live", False)),
        "source_name": str(item.get("detected_source") or default_source),
    }


def get_history_items(
    provider: str,
    primary_track: dict[str, Any],
    parsed_args: ParsedArgs,
    limit: int = 4,
) -> list[dict[str, Any]]:
    """Fetch up to `limit` recent tracks for `layout=history`."""
    raw_items: list[dict[str, Any]] = []
    if primary_track:
        raw_items.append(primary_track)

    try:
        if provider == "spotify" and ENV_VARS.has_spotify():
            sp_api = SpotifyAPI(
                client_id=ENV_VARS.CLIENT_ID or "",
                client_secret=ENV_VARS.CLIENT_SECRET or "",
                refresh_token=ENV_VARS.REFRESH_TOKEN or "",
            )
            recent = sp_api.make_request(f"me/player/recently-played?limit={limit}")
            for entry in recent.get("items", []):
                tr = entry.get("track") if isinstance(entry, dict) else None
                if isinstance(tr, dict):
                    raw_items.append({**tr, "is_live": False})
        elif provider == "listenbrainz":
            lb_user = parsed_args.username or ENV_VARS.LISTENBRAINZ_USERNAME
            if lb_user:
                lb_api = ListenBrainzAPI(username=lb_user)
                listens = lb_api.get_recent_listens(count=limit).get("payload", {}).get("listens", [])
                for listen in listens:
                    if isinstance(listen, dict):
                        raw_items.append(normalize_listenbrainz_track(listen, is_live=False))
        elif provider == "lastfm" and ENV_VARS.has_lastfm():
            lfm_api = LastFMAPI(
                api_key=ENV_VARS.LASTFM_API_KEY or "",
                username=ENV_VARS.LASTFM_USERNAME or "",
            )
            tracks = lfm_api.get_recent_tracks(limit=limit).get("recenttracks", {}).get("track", [])
            if isinstance(tracks, dict):
                tracks = [tracks]
            for tr in tracks:
                if isinstance(tr, dict):
                    norm = normalize_lastfm_track(tr)
                    norm["is_live"] = tr.get("@attr", {}).get("nowplaying") == "true"
                    raw_items.append(norm)
    except (RequestException, RuntimeError, ValueError):
        pass

    deduped: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in raw_items:
        summary = _extract_track_summary(
            item,
            default_source=parsed_args.source.value if parsed_args.source != SOURCE.AUTO else provider,
            clean_titles=parsed_args.clean_title,
        )
        key = (summary["name"].lower(), summary["artist"].lower())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(summary)
        if len(deduped) >= limit:
            break
    return deduped


def make_svg_widget() -> str:
    """Returns the HTML of the widget to be rendered."""
    parsed_args = parse_request_args(request.args)
    track, provider = get_track_with_provider(
        parsed_args.provider,
        parsed_args.recently_playing,
        parsed_args.username,
    )
    template_variables = prepare_widget_template_variables(
        parsed_args, track, provider
    )
    if parsed_args.layout == LAYOUT.HISTORY:
        template_variables["history_items"] = get_history_items(
            provider, track, parsed_args, limit=4
        )
    return render_template("widget.html", **template_variables)


def make_about_page() -> str:
    """Returns the HTML of the about page to be rendered."""
    try:
        parse_request_args(request.args)
        query_string = request.query_string.decode("utf-8")
    except ValueError:
        query_string = ""

    banner_url = f"/?{query_string}" if query_string else "/"
    base_url = request.host_url.rstrip("/")
    banner_abs_url = f"{base_url}{banner_url}"
    return render_template(
        "about.html",
        banner_url=banner_url,
        banner_abs_url=banner_abs_url,
        base_url=base_url,
        page_url=request.url,
    )
