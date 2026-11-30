from os import getenv

from app.modules.paths import PATHS
from dotenv import load_dotenv


class ENV_VARS:
    load_dotenv(PATHS.ROOT_DIRECTORY / ".env")

    REFRESH_TOKEN: str | None = getenv("REFRESH_TOKEN")
    CLIENT_ID: str | None = getenv("CLIENT_ID")
    CLIENT_SECRET: str | None = getenv("CLIENT_SECRET")
    LASTFM_API_KEY: str | None = getenv("LASTFM_API_KEY")
    LASTFM_USERNAME: str | None = getenv("LASTFM_USERNAME")
    LISTENBRAINZ_USERNAME: str | None = getenv("LISTENBRAINZ_USERNAME")

    @classmethod
    def has_spotify(cls) -> bool:
        return all({cls.REFRESH_TOKEN, cls.CLIENT_ID, cls.CLIENT_SECRET})

    @classmethod
    def has_lastfm(cls) -> bool:
        return all({cls.LASTFM_API_KEY, cls.LASTFM_USERNAME})

    @classmethod
    def has_listenbrainz(cls) -> bool:
        return bool(cls.LISTENBRAINZ_USERNAME)
