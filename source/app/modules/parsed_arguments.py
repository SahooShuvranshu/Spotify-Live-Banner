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


class PROVIDER(Enum):
    AUTO = "auto"
    SPOTIFY = "spotify"
    LISTENBRAINZ = "listenbrainz"
    LASTFM = "lastfm"


class CONSTANTS:
    HEX_CODE_LENGTH: int = 6
    MIN_WIDGET_WIDTH: int = 400  # Unused for now but will be used in the future
    MAX_WIDGET_WIDTH: int = 800  # Unused for now but will be used in the future


@dataclass(frozen=True)
class ParsedArgs:
    spin: bool = False
    scan: bool = False
    recently_playing: bool = False
    adaptive: bool = False
    blur: bool = False
    theme: THEME = THEME.LIGHT
    eq_color: str = COLORS.SPOTIFY_GREEN
    width: int = 500  # Unused for now but will be used in the future
    provider: PROVIDER = PROVIDER.AUTO
    username: str | None = None

    @property
    def main_background_color(self) -> str:
        if self.theme == THEME.LIGHT:
            return COLORS.GITHUB_LIGHT
        elif self.theme == THEME.DARK:
            return COLORS.GITHUB_DARK
        elif self.theme == THEME.GLASS:
            return "rgba(31, 41, 55, 0.7)"  # Dark grey glass
        return COLORS.GITHUB_LIGHT

    @property
    def scan_color_background(self) -> str:
        if self.theme in {THEME.LIGHT, THEME.GLASS}:
            return COLORS.BLACK
        else:
            return COLORS.WHITE

    @property
    def scan_color_foreground(self) -> str:
        # The scannables.scdn.co API requires a text color
        if self.theme == THEME.LIGHT:
            return "white"
        else:
            return "black"

    @property
    def title_color(self) -> str:
        if self.theme == THEME.LIGHT:
            return COLORS.BLACK
        else:
            return COLORS.WHITE

    @property
    def subtitle_color(self) -> str:
        if self.theme == THEME.GLASS:
            return "#94a3b8"
        return COLORS.GREY

    @property
    def bar_count(self) -> int:
        return 10 if self.scan else 12

    @staticmethod
    def is_truhty(value: str) -> bool:
        return value.lower() in {
            "true",
            "1",
            "yes",
            "on",
        }

    @staticmethod
    def parse_request_args(request_args: MultiDict[str, str]) -> dict[str, Any]:
        return {
            "spin": ParsedArgs.is_truhty(
                request_args.get("spin", "false", type=str)
            ),
            "scan": ParsedArgs.is_truhty(
                request_args.get("scan", "false", type=str)
            ),
            "recently_playing": ParsedArgs.is_truhty(
                request_args.get("recently_playing", "false", type=str)
            ),
            "adaptive": ParsedArgs.is_truhty(
                request_args.get("adaptive", "false", type=str)
            ),
            "blur": ParsedArgs.is_truhty(
                request_args.get("blur", "false", type=str)
            ),
            "theme": THEME(
                request_args.get("theme", THEME.LIGHT.value, type=str)
            ),
            "eq_color": request_args.get(
                "eq_color", COLORS.SPOTIFY_GREEN, type=str
            ).lstrip("#"),
            "width": request_args.get(
                "width", CONSTANTS.MAX_WIDGET_WIDTH, type=int
            ),
            "provider": PROVIDER(
                request_args.get("provider", PROVIDER.AUTO.value, type=str)
            ),
            "username": (request_args.get("username", "", type=str).strip() or None),
        }

    def __post_init__(self) -> None:
        self._validate_spin()
        self._validate_scan()
        self._validate_recently_playing()
        self._validate_adaptive()
        self._validate_blur()
        self._validate_theme()
        self._validate_eq_color()
        self._validate_width()
        self._validate_provider()
        self._validate_username()

    def _validate_spin(self) -> None:
        if not isinstance(self.spin, bool):
            raise TypeError("`spin` must be of type `bool`.")

    def _validate_scan(self) -> None:
        if not isinstance(self.scan, bool):
            raise TypeError("`scan` must be of type `bool`.")

    def _validate_recently_playing(self) -> None:
        if not isinstance(self.recently_playing, bool):
            raise TypeError("`recently_playing` must be of type `bool`.")

    def _validate_adaptive(self) -> None:
        if not isinstance(self.adaptive, bool):
            raise TypeError("`adaptive` must be of type `bool`.")

    def _validate_blur(self) -> None:
        if not isinstance(self.blur, bool):
            raise TypeError("`blur` must be of type `bool`.")

    def _validate_theme(self) -> None:
        if self.theme not in THEME:
            raise ValueError("`theme` must be an instance of `THEME`.")

    def _validate_eq_color(self) -> None:
        if not isinstance(self.eq_color, str):
            raise TypeError("`eq_color` must be of type `str`.")
        if (
            self.eq_color != "rainbow"
            and not HEX_COLOR_PATTERN.match(self.eq_color)
        ):
            raise ValueError(
                "`eq_color` must be a valid 6-character hex color code or 'rainbow'."
            )

    def _validate_width(self) -> None:
        if not isinstance(self.width, int):
            raise TypeError("`width` must be of type `int`.")
        if not (CONSTANTS.MIN_WIDGET_WIDTH <= self.width <= CONSTANTS.MAX_WIDGET_WIDTH):
            raise ValueError(
                f"Width must be ∈ [{CONSTANTS.MIN_WIDGET_WIDTH}, {CONSTANTS.MAX_WIDGET_WIDTH}]."
            )

    def _validate_provider(self) -> None:
        if self.provider not in PROVIDER:
            raise ValueError("`provider` must be an instance of `PROVIDER`.")

    def _validate_username(self) -> None:
        if self.username is not None and not USERNAME_PATTERN.match(self.username):
            raise ValueError(
                "`username` may only contain letters, numbers, '.', '_', and '-' (1-64 chars)."
            )
