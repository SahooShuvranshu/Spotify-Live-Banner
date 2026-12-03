import re
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.modules.colors import COLORS
from werkzeug.datastructures import MultiDict

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
HEX_COLOR_PATTERN = re.compile(r"^[0-9a-fA-F]{6}$")


class THEME(Enum):
    LIGHT = "light"
    DARK = "dark"
    GLASS = "glass"
    APPLE = "apple"
    TOKYO = "tokyo"
    CATPPUCCIN = "catppuccin"
    RETRO = "retro"


class LAYOUT(Enum):
    CARD = "card"
    COMPACT = "compact"
    MINIMAL = "minimal"
    HISTORY = "history"


class EQ_STYLE(Enum):
    BARS = "bars"
    WAVE = "wave"
    NONE = "none"


class SOURCE(Enum):
    AUTO = "auto"
    SPOTIFY = "spotify"
    YOUTUBE = "youtube"
    YTMUSIC = "ytmusic"
    YMUSIC = "ymusic"
    NUCLEAR = "nuclear"
    SOUNDCLOUD = "soundcloud"
    APPLE = "apple"
    LISTENBRAINZ = "listenbrainz"
    LASTFM = "lastfm"


class PROVIDER(Enum):
    AUTO = "auto"
    SPOTIFY = "spotify"
    LISTENBRAINZ = "listenbrainz"
    LASTFM = "lastfm"


class CONSTANTS:
    HEX_CODE_LENGTH: int = 6
    MIN_WIDGET_WIDTH: int = 400
    MAX_WIDGET_WIDTH: int = 800


@dataclass(frozen=True)
class ParsedArgs:
    spin: bool = False
    scan: bool = False
    recently_playing: bool = True
    adaptive: bool = False
    blur: bool = False
    progress: bool = False
    clean_title: bool = False
    theme: THEME = THEME.LIGHT
    layout: LAYOUT = LAYOUT.CARD
    eq_style: EQ_STYLE = EQ_STYLE.BARS
    eq_color: str = COLORS.SPOTIFY_GREEN
    width: int = 495
    provider: PROVIDER = PROVIDER.AUTO
    source: SOURCE = SOURCE.AUTO
    username: str | None = None

    @property
    def widget_height(self) -> int:
        if self.layout == LAYOUT.COMPACT:
            return 88
        if self.layout == LAYOUT.MINIMAL:
            return 140
        if self.layout == LAYOUT.HISTORY:
            return 236
        return 160

    @property
    def main_background_color(self) -> str:
        mapping = {
            THEME.LIGHT: COLORS.GITHUB_LIGHT,
            THEME.DARK: COLORS.GITHUB_DARK,
            THEME.GLASS: "rgba(31, 41, 55, 0.7)",
            THEME.APPLE: "linear-gradient(135deg, #fc3c44 0%, #fb233b 100%)",
            THEME.TOKYO: COLORS.TOKYO_BG,
            THEME.CATPPUCCIN: COLORS.CATPPUCCIN_BG,
            THEME.RETRO: COLORS.RETRO_BG,
        }
        return mapping.get(self.theme, COLORS.GITHUB_LIGHT)

    @property
    def scan_color_background(self) -> str:
        if self.theme in {THEME.LIGHT, THEME.GLASS}:
            return COLORS.BLACK
        return COLORS.WHITE

    @property
    def scan_color_foreground(self) -> str:
        if self.theme == THEME.LIGHT:
            return "white"
        return "black"

    @property
    def title_color(self) -> str:
        if self.theme == THEME.LIGHT:
            return COLORS.BLACK
        if self.theme == THEME.CATPPUCCIN:
            return "CDD6F4"
        if self.theme == THEME.TOKYO:
            return "C0CAF5"
        if self.theme == THEME.RETRO:
            return "FEF3C7"
        return COLORS.WHITE

    @property
    def subtitle_color(self) -> str:
        if self.theme == THEME.GLASS:
            return "#94a3b8"
        if self.theme == THEME.APPLE:
            return "rgba(255, 255, 255, 0.82)"
        if self.theme == THEME.TOKYO:
            return "#7AA2F7"
        if self.theme == THEME.CATPPUCCIN:
            return "#BAC2DE"
        if self.theme == THEME.RETRO:
            return "#F59E0B"
        return COLORS.GREY

    @property
    def bar_count(self) -> int:
        if self.eq_style == EQ_STYLE.NONE:
            return 0
        if self.layout == LAYOUT.COMPACT:
            return 6
        return 10 if self.scan else 12

    @staticmethod
    def is_truhty(value: str) -> bool:
        return value.lower() in {"true", "1", "yes", "on"}

    @staticmethod
    def parse_request_args(request_args: MultiDict[str, str]) -> dict[str, Any]:
        theme = THEME(request_args.get("theme", THEME.LIGHT.value, type=str))
        default_eq = {
            THEME.TOKYO: COLORS.TOKYO_ACCENT,
            THEME.CATPPUCCIN: COLORS.CATPPUCCIN_ACCENT,
            THEME.RETRO: COLORS.RETRO_ACCENT,
            THEME.APPLE: COLORS.WHITE,
        }.get(theme, COLORS.SPOTIFY_GREEN)
        return {
            "spin": ParsedArgs.is_truhty(request_args.get("spin", "false", type=str)),
            "scan": ParsedArgs.is_truhty(request_args.get("scan", "false", type=str)),
            "recently_playing": ParsedArgs.is_truhty(
                request_args.get("recently_playing", "true", type=str)
            ),
            "adaptive": ParsedArgs.is_truhty(request_args.get("adaptive", "false", type=str)),
            "blur": ParsedArgs.is_truhty(request_args.get("blur", "false", type=str)),
            "progress": ParsedArgs.is_truhty(request_args.get("progress", "false", type=str)),
            "clean_title": ParsedArgs.is_truhty(request_args.get("clean_title", "false", type=str)),
            "theme": theme,
            "layout": LAYOUT(request_args.get("layout", LAYOUT.CARD.value, type=str)),
            "eq_style": EQ_STYLE(request_args.get("eq_style", EQ_STYLE.BARS.value, type=str)),
            "eq_color": request_args.get("eq_color", default_eq, type=str).lstrip("#"),
            "width": request_args.get("width", 495, type=int),
            "provider": PROVIDER(request_args.get("provider", PROVIDER.AUTO.value, type=str)),
            "source": SOURCE(request_args.get("source", SOURCE.AUTO.value, type=str)),
            "username": (request_args.get("username", "", type=str).strip() or None),
        }

    def __post_init__(self) -> None:
        for flag_name in ("spin", "scan", "recently_playing", "adaptive", "blur", "progress", "clean_title"):
            if not isinstance(getattr(self, flag_name), bool):
                raise TypeError(f"`{flag_name}` must be of type `bool`.")
        if self.theme not in THEME:
            raise ValueError("`theme` must be an instance of `THEME`.")
        if self.layout not in LAYOUT:
            raise ValueError("`layout` must be an instance of `LAYOUT`.")
        if self.eq_style not in EQ_STYLE:
            raise ValueError("`eq_style` must be an instance of `EQ_STYLE`.")
        if not isinstance(self.eq_color, str):
            raise TypeError("`eq_color` must be of type `str`.")
        if self.eq_color != "rainbow" and not HEX_COLOR_PATTERN.match(self.eq_color):
            raise ValueError(
                "`eq_color` must be a valid 6-character hex color code or 'rainbow'."
            )
        if not isinstance(self.width, int):
            raise TypeError("`width` must be of type `int`.")
        if not (CONSTANTS.MIN_WIDGET_WIDTH <= self.width <= CONSTANTS.MAX_WIDGET_WIDTH):
            raise ValueError(
                f"Width must be ∈ [{CONSTANTS.MIN_WIDGET_WIDTH}, {CONSTANTS.MAX_WIDGET_WIDTH}]."
            )
        if self.provider not in PROVIDER:
            raise ValueError("`provider` must be an instance of `PROVIDER`.")
        if self.source not in SOURCE:
            raise ValueError("`source` must be an instance of `SOURCE`.")
        if self.username is not None and not USERNAME_PATTERN.match(self.username):
            raise ValueError(
                "`username` may only contain letters, numbers, '.', '_', and '-' (1-64 chars)."
            )
