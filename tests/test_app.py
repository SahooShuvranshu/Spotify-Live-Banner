import concurrent.futures
import unittest
from unittest.mock import MagicMock, patch

from app import create_app
from app.modules.base64 import BASE_64
from app.modules.functions import (
    ART_URL_CACHE,
    BASE64_CACHE,
    COLOR_CACHE,
    LASTFM_PLACEHOLDER_HASH,
    SPOTIFY_TOKEN_CACHE,
    TRACK_CACHE,
    LastFMAPI,
    ListenBrainzAPI,
    SpotifyAPI,
    get_base_64_track_image,
    get_listenbrainz_track,
    get_track_with_provider,
    normalize_lastfm_track,
    normalize_listenbrainz_track,
    parse_request_args,
)
from app.modules.parsed_arguments import PROVIDER
from werkzeug.datastructures import MultiDict


class TestSpotifyLiveBanner(unittest.TestCase):
    def setUp(self) -> None:
        TRACK_CACHE.clear()
        ART_URL_CACHE.clear()
        BASE64_CACHE.clear()
        COLOR_CACHE.clear()
        SPOTIFY_TOKEN_CACHE.clear()
        self.app = create_app()
        self.client = self.app.test_client()

    def test_health_and_favicon(self) -> None:
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.data, b"OK")

        favicon = self.client.get("/favicon.ico")
        self.assertEqual(favicon.status_code, 200)
        self.assertEqual(favicon.mimetype, "image/svg+xml")

    def test_about_page(self) -> None:
        resp = self.client.get("/about")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"ListenBrainz", resp.data)
        self.assertIn(b"contact@sahooshuvranshu.is-a.dev", resp.data)
        self.assertNotIn(b"tthn0", resp.data)

    def test_lastfm_placeholder_filtered(self) -> None:
        track = normalize_lastfm_track(
            {
                "name": "Track A",
                "artist": {"#text": "Artist A"},
                "image": [
                    {
                        "#text": f"https://lastfm.freetls.fastly.net/i/u/300x300/{LASTFM_PLACEHOLDER_HASH}.png"
                    }
                ],
            }
        )
        self.assertEqual(track["album"]["images"], [])

    def test_lastfm_json_error_raises_runtime_error(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"error": 10, "message": "Invalid API key"}
        with patch("app.modules.functions.HTTP_SESSION.get", return_value=mock_resp):
            api = LastFMAPI("bad-key", "user")
            with self.assertRaises(RuntimeError):
                api.get_recent_tracks()

    def test_listenbrainz_caa_release_mbid_and_fallback(self) -> None:
        track = normalize_listenbrainz_track(
            {
                "track_metadata": {
                    "track_name": "Midnight City",
                    "artist_name": "M83",
                    "mbid_mapping": {"caa_release_mbid": "caa-1234"},
                }
            }
        )
        self.assertEqual(track["name"], "Midnight City")
        self.assertEqual(track["artists"][0]["name"], "M83")
        self.assertIn("caa-1234", track["album"]["images"][0]["url"])

        with patch(
            "app.modules.functions.get_itunes_cover_art",
            return_value="https://is1-ssl.mzstatic.com/image/thumb/600x600bb.jpg",
        ):
            fallback_track = normalize_listenbrainz_track(
                {
                    "track_metadata": {
                        "track_name": "Untagged Song",
                        "artist_name": "Indie Artist",
                    }
                }
            )
            self.assertIn("600x600bb.jpg", fallback_track["album"]["images"][0]["url"])

    def test_listenbrainz_recent_fallback(self) -> None:
        lb_api = ListenBrainzAPI("tester")
        with patch.object(
            lb_api, "get_playing_now", return_value={"payload": {"listens": []}}
        ), patch.object(
            lb_api,
            "get_recent_listens",
            return_value={
                "payload": {
                    "listens": [
                        {
                            "track_metadata": {
                                "track_name": "Recent Song",
                                "artist_name": "Recent Artist",
                                "additional_info": {"release_mbid": "rel-999"},
                            }
                        }
                    ]
                }
            },
        ):
            self.assertIsNone(get_listenbrainz_track(lb_api, recently_playing=False))
            recent = get_listenbrainz_track(lb_api, recently_playing=True)
            self.assertIsNotNone(recent)
            assert recent is not None
            self.assertEqual(recent["name"], "Recent Song")

    def test_spotify_token_cached(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"access_token": "tok_123", "expires_in": 3600}
        with patch("app.modules.functions.HTTP_SESSION.post", return_value=mock_resp) as post_mock:
            api = SpotifyAPI("cid", "csec", "rtok")
            self.assertEqual(api.get_token(), "tok_123")
            self.assertEqual(api.get_token(), "tok_123")
            self.assertEqual(post_mock.call_count, 1)

    def test_track_cache_and_svg_render(self) -> None:
        with patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", "testuser"), \
             patch(
                 "app.modules.functions.ListenBrainzAPI.get_playing_now",
                 return_value={
                     "payload": {
                         "listens": [
                             {
                                 "track_metadata": {
                                     "track_name": "Cached Track",
                                     "artist_name": "Cached Artist",
                                     "additional_info": {"release_mbid": "mbid-1"},
                                 }
                             }
                         ]
                     }
                 },
             ) as lb_mock, \
             patch("app.modules.functions.ImageLoader.load_base_64_image_from_url", return_value="AAAA"):
            t1, p1 = get_track_with_provider(PROVIDER.LISTENBRAINZ, False)
            t2, _p2 = get_track_with_provider(PROVIDER.LISTENBRAINZ, False)
            self.assertEqual(p1, "listenbrainz")
            self.assertEqual(t1["name"], t2["name"])
            self.assertEqual(lb_mock.call_count, 1)

            svg_resp = self.client.get("/?provider=listenbrainz&theme=glass")
            self.assertEqual(svg_resp.status_code, 200)
            self.assertEqual(svg_resp.mimetype, "image/svg+xml")
            self.assertIn(b"Cached Track", svg_resp.data)
            etag = svg_resp.headers.get("ETag")
            self.assertIsNotNone(etag)

            cond_resp = self.client.get(
                "/?provider=listenbrainz&theme=glass",
                headers={"If-None-Match": etag or ""},
            )
            self.assertEqual(cond_resp.status_code, 304)
            self.assertEqual(cond_resp.data, b"")

    def test_username_override_without_env_and_validation(self) -> None:
        with patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", None), \
             patch(
                 "app.modules.functions.ListenBrainzAPI.get_playing_now",
                 return_value={
                     "payload": {
                         "listens": [
                             {
                                 "track_metadata": {
                                     "track_name": "Guest Track",
                                     "artist_name": "Guest Artist",
                                     "additional_info": {"release_mbid": "mbid-guest"},
                                 }
                             }
                         ]
                     }
                 },
             ), \
             patch("app.modules.functions.ImageLoader.load_base_64_image_from_url", return_value="AAAA"):
            resp = self.client.get("/?provider=listenbrainz&username=guest_user")
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"Guest Track", resp.data)

        bad_resp = self.client.get("/?provider=listenbrainz&username=../bad")
        self.assertEqual(bad_resp.status_code, 400)
        self.assertEqual(bad_resp.headers.get("Cache-Control"), "no-store")
        self.assertEqual(bad_resp.headers.get("X-Content-Type-Options"), "nosniff")

    def test_about_xss_and_invalid_query_safe(self) -> None:
        resp = self.client.get("/about?theme=<script>alert(1)</script>")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn(b"<script>alert(1)</script>", resp.data)
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")

        err_svg = self.client.get("/?theme=<script>alert(1)</script>")
        self.assertEqual(err_svg.status_code, 400)
        self.assertNotIn(b"<script>", err_svg.data)
        self.assertIn(b"INVALID PARAMETER", err_svg.data)

        with patch("app.modules.functions.ENV_VARS.CLIENT_ID", None), \
             patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", None), \
             patch("app.modules.functions.ENV_VARS.LASTFM_API_KEY", None):
            setup_svg = self.client.get("/")
            self.assertEqual(setup_svg.status_code, 503)
            self.assertIn(b"SETUP REQUIRED", setup_svg.data)
            self.assertIn(b"No Music Provider Configured", setup_svg.data)

    def test_cover_art_caa_failure_falls_back_to_itunes_then_placeholder(self) -> None:
        track = {
            "name": "Track X",
            "artists": [{"name": "Artist X"}],
            "album": {"images": [{"url": "https://coverartarchive.org/release/missing/front-250"}]},
        }
        with patch(
            "app.modules.functions.ImageLoader.load_base_64_image_from_url",
            side_effect=[RuntimeError("404"), "ITUNES_B64"],
        ), patch(
            "app.modules.functions.get_itunes_cover_art",
            return_value="https://is1-ssl.mzstatic.com/image/thumb/600x600bb.jpg",
        ):
            self.assertEqual(get_base_64_track_image(track, is_playing=True), "ITUNES_B64")

        with patch(
            "app.modules.functions.ImageLoader.load_base_64_image_from_url",
            side_effect=RuntimeError("404"),
        ), patch("app.modules.functions.get_itunes_cover_art", return_value=""):
            self.assertEqual(
                get_base_64_track_image(track, is_playing=True), BASE_64.PLACEHOLDER_IMAGE
            )

    def test_eq_color_parsing_and_validation(self) -> None:
        parsed = parse_request_args(MultiDict([("eq_color", "#1ED760")]))
        self.assertEqual(parsed.eq_color, "1ED760")
        with self.assertRaises(ValueError):
            parse_request_args(MultiDict([("eq_color", "ZZZZZZ")]))
        apple_parsed = parse_request_args(MultiDict([("theme", "apple")]))
        self.assertEqual(apple_parsed.theme.value, "apple")

    def test_ttl_cache_thread_safety_and_eviction(self) -> None:
        from app.modules.functions import TTLCache

        cache: TTLCache[int] = TTLCache(max_items=32, ttl_seconds=60)

        def worker(offset: int) -> None:
            for i in range(100):
                k = f"k_{(offset + i) % 50}"
                cache.set(k, i)
                cache.get(k)

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(worker, range(8)))
        self.assertLessEqual(len(cache._data), 32)

    def test_malformed_track_payload_safe_and_escaped(self) -> None:
        from app.modules.functions import prepare_widget_template_variables

        malformed = {"name": None, "artists": [], "album": None}
        with self.app.test_request_context("/"):
            args = parse_request_args(MultiDict([("adaptive", "true"), ("theme", "apple")]))
            tpl_vars = prepare_widget_template_variables(args, malformed, "listenbrainz")
            self.assertEqual(tpl_vars["track_name"], "Unknown Track")
            self.assertEqual(tpl_vars["track_artist"], "Unknown Artist")

        with patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", "xss_test"), \
             patch(
                 "app.modules.functions.ListenBrainzAPI.get_playing_now",
                 return_value={
                     "payload": {
                         "listens": [
                             {
                                 "track_metadata": {
                                     "track_name": "<script>alert(1)</script>",
                                     "artist_name": "Bob & <Alice>",
                                 }
                             }
                         ]
                     }
                 },
             ), \
             patch("app.modules.functions.get_itunes_cover_art", return_value=""):
            resp = self.client.get("/?provider=listenbrainz")
            self.assertEqual(resp.status_code, 200)
            self.assertNotIn(b"<script>alert(1)</script>", resp.data)
            self.assertIn(b"&lt;script&gt;alert(1)&lt;/script&gt;", resp.data)

    def test_youtube_and_soundcloud_detection_and_card_variations(self) -> None:
        yt_track = normalize_listenbrainz_track(
            {
                "track_metadata": {
                    "track_name": "Lo-Fi Beats",
                    "artist_name": "ChilledCow",
                    "additional_info": {
                        "origin_url": "https://music.youtube.com/watch?v=dQw4w9WgXcQ",
                        "music_service": "music.youtube.com",
                    },
                }
            },
            is_live=True,
        )
        self.assertEqual(yt_track["detected_source"], "ytmusic")
        self.assertTrue(yt_track["is_live"])
        self.assertIn("i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg", yt_track["album"]["images"][0]["url"])

        sc_oembed = MagicMock()
        sc_oembed.status_code = 200
        sc_oembed.json.return_value = {"thumbnail_url": "https://i1.sndcdn.com/artworks-123.jpg"}
        with patch("app.modules.functions.HTTP_SESSION.get", return_value=sc_oembed):
            sc_track = normalize_listenbrainz_track(
                {
                    "track_metadata": {
                        "track_name": "Indie Remix",
                        "artist_name": "SC Artist",
                        "additional_info": {"origin_url": "https://soundcloud.com/artist/track"},
                    }
                },
                is_live=False,
            )
            self.assertEqual(sc_track["detected_source"], "soundcloud")
            self.assertEqual(
                sc_track["album"]["images"][0]["url"], "https://i1.sndcdn.com/artworks-123.jpg"
            )

        with patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", "varied"), \
             patch(
                 "app.modules.functions.ListenBrainzAPI.get_playing_now",
                 return_value={
                     "payload": {
                         "listens": [
                             {
                                 "track_metadata": {
                                     "track_name": "Synth Song",
                                     "artist_name": "Tokyo Artist",
                                     "additional_info": {"origin_url": "https://youtu.be/dQw4w9WgXcQ"},
                                 }
                             }
                         ]
                     }
                 },
             ), \
             patch("app.modules.functions.ImageLoader.load_base_64_image_from_url", return_value="AAAA"):
            for url, expected in [
                ("/?provider=listenbrainz&theme=tokyo&layout=compact&eq_style=wave&width=520", b'height="88"'),
                ("/?provider=listenbrainz&theme=catppuccin&layout=minimal&eq_style=none", b'height="140"'),
                ("/?provider=listenbrainz&theme=retro&source=soundcloud", b"#FF5500"),
            ]:
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
                self.assertIn(expected, resp.data)

    def test_idle_listenbrainz_in_auto_mode_renders_idle_banner(self) -> None:
        with patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", "SahooShuvransu"), \
             patch("app.modules.functions.ListenBrainzAPI.get_playing_now", return_value={"payload": {"listens": []}}), \
             patch("app.modules.functions.ListenBrainzAPI.get_recent_listens", return_value={"payload": {"listens": []}}):
            resp = self.client.get("/?recently_playing=true")
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"Not Listening Anything", resp.data)
            self.assertIn(b"ListenBrainz", resp.data)

        sp_track = normalize_listenbrainz_track(
            {
                "track_metadata": {
                    "track_name": "DtMF",
                    "artist_name": "Bad Bunny",
                    "additional_info": {
                        "music_service": "spotify.com",
                        "origin_url": "https://open.spotify.com/track/3sK8wGT43QFpWrvNQsrQya",
                        "spotify_id": "https://open.spotify.com/track/3sK8wGT43QFpWrvNQsrQya",
                    },
                    "mbid_mapping": {"caa_release_mbid": "c9e6b642-a6d9-4b22-8ec1-16c47b6143fc"},
                }
            }
        )
        self.assertEqual(sp_track["detected_source"], "spotify")
        self.assertEqual(sp_track["uri"], "spotify:track:3sK8wGT43QFpWrvNQsrQya")

    def test_rainbow_full_spectrum_and_preserved_with_adaptive(self) -> None:
        with patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", "rb"), \
             patch(
                 "app.modules.functions.ListenBrainzAPI.get_playing_now",
                 return_value={
                     "payload": {
                         "listens": [
                             {
                                 "track_metadata": {
                                     "track_name": "Prism",
                                     "artist_name": "Spectrum",
                                     "additional_info": {"release_mbid": "mbid-rb"},
                                 }
                             }
                         ]
                     }
                 },
             ), \
             patch("app.modules.functions.ImageLoader.load_base_64_image_from_url", return_value="AAAA"):
            resp = self.client.get("/?provider=listenbrainz&theme=glass&adaptive=true&eq_color=rainbow&eq_style=wave")
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"#FF0000", resp.data)
            self.assertIn(b"#FF00FF", resp.data)
            self.assertIn(b"animation: rainbow 2.5s linear infinite", resp.data)

    def test_album_art_fallbacks_include_spotify_oembed_and_deezer(self) -> None:
        from app.modules.functions import (
            ART_URL_CACHE,
            get_base_64_track_image_with_url,
            normalize_listenbrainz_track,
        )

        ART_URL_CACHE.clear()
        with patch("app.modules.functions.get_itunes_cover_art", return_value=""), \
             patch("app.modules.functions.get_deezer_cover_art", return_value="https://e-cdns-images.dzcdn.net/images/cover/abc/500x500.jpg"):
            track = normalize_listenbrainz_track(
                {
                    "track_metadata": {
                        "track_name": "Indie Song",
                        "artist_name": "Indie Artist",
                        "additional_info": {},
                    }
                }
            )
        self.assertEqual(
            track["album"]["images"][0]["url"],
            "https://e-cdns-images.dzcdn.net/images/cover/abc/500x500.jpg",
        )

        # Primary Cover Art Archive 404s -> falls back to Spotify oEmbed -> iTunes -> Deezer
        fake_track = {
            "name": "Test Track",
            "artists": [{"name": "Test Artist"}],
            "id": "43iIQbw5hx986dUEZbr3eN",
            "album": {"images": [{"url": "https://coverartarchive.org/release/missing/front-250"}]},
        }

        def fake_load(url: str) -> str:
            if "coverartarchive.org" in url:
                raise OSError("404")
            return f"B64:{url}"

        with patch("app.modules.functions.get_spotify_oembed_cover_art", return_value="https://i.scdn.co/image/test"), \
             patch("app.modules.functions.get_itunes_cover_art", return_value=""), \
             patch("app.modules.functions.get_deezer_cover_art", return_value=""), \
             patch("app.modules.functions.ImageLoader.load_base_64_image_from_url", side_effect=fake_load):
            encoded, resolved_url = get_base_64_track_image_with_url(fake_track, is_playing=True)
        self.assertEqual(encoded, "B64:https://i.scdn.co/image/test")
        self.assertEqual(resolved_url, "https://i.scdn.co/image/test")

    def test_auto_provider_prefers_live_across_all_providers_before_recent(self) -> None:
        from app.modules.functions import TRACK_CACHE, _fetch_track_with_provider
        from app.modules.parsed_arguments import PROVIDER

        TRACK_CACHE.clear()
        with patch("app.modules.functions.ENV_VARS.has_spotify", return_value=True), \
             patch("app.modules.functions.ENV_VARS.CLIENT_ID", "cid"), \
             patch("app.modules.functions.ENV_VARS.CLIENT_SECRET", "csec"), \
             patch("app.modules.functions.ENV_VARS.REFRESH_TOKEN", "rtok"), \
             patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", "SahooShuvransu"), \
             patch(
                 "app.modules.functions.get_spotify_track",
                 side_effect=lambda _api, recent: {"name": "Old Spotify"} if recent else None,
             ), \
             patch(
                 "app.modules.functions.get_listenbrainz_track",
                 side_effect=lambda _api, recent: {"name": "Live YMusic", "is_live": True},
             ):
            track, provider = _fetch_track_with_provider(PROVIDER.AUTO, recently_playing=True)
        self.assertEqual(provider, "listenbrainz")
        self.assertEqual(track["name"], "Live YMusic")

        # When nothing is live anywhere, recent fallback still works across providers
        with patch("app.modules.functions.ENV_VARS.has_spotify", return_value=False), \
             patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", "SahooShuvransu"), \
             patch("app.modules.functions.ENV_VARS.has_lastfm", return_value=True), \
             patch("app.modules.functions.ENV_VARS.LASTFM_API_KEY", "k"), \
             patch("app.modules.functions.ENV_VARS.LASTFM_USERNAME", "u"), \
             patch("app.modules.functions.get_listenbrainz_track", return_value=None), \
             patch(
                 "app.modules.functions.get_lastfm_track",
                 side_effect=lambda _api, recent: {"name": "Lastfm Recent", "is_live": False} if recent else None,
             ):
            track, provider = _fetch_track_with_provider(PROVIDER.AUTO, recently_playing=True)
        self.assertEqual(provider, "lastfm")
        self.assertEqual(track["name"], "Lastfm Recent")

    def test_auto_provider_picks_newest_recent_timestamp_and_cleans_title(self) -> None:
        from app.modules.functions import (
            TRACK_CACHE,
            _fetch_track_with_provider,
            clean_track_title,
        )
        from app.modules.parsed_arguments import PROVIDER

        self.assertEqual(clean_track_title("JAWNY - Honeypie (Official Video)", "JAWNY"), "Honeypie")
        self.assertEqual(clean_track_title("Midnight City [Lyrics]", "M83"), "Midnight City")

        TRACK_CACHE.clear()
        with patch("app.modules.functions.ENV_VARS.has_spotify", return_value=True), \
             patch("app.modules.functions.ENV_VARS.CLIENT_ID", "cid"), \
             patch("app.modules.functions.ENV_VARS.CLIENT_SECRET", "csec"), \
             patch("app.modules.functions.ENV_VARS.REFRESH_TOKEN", "rtok"), \
             patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", "SahooShuvransu"), \
             patch(
                 "app.modules.functions.get_spotify_track",
                 side_effect=lambda _api, recent: {"name": "Old Spotify", "played_at": 1000} if recent else None,
             ), \
             patch(
                 "app.modules.functions.get_listenbrainz_track",
                 side_effect=lambda _api, recent: {"name": "Newer YMusic", "played_at": 2000} if recent else None,
             ):
            track, provider = _fetch_track_with_provider(PROVIDER.AUTO, recently_playing=True)
        self.assertEqual(provider, "listenbrainz")
        self.assertEqual(track["name"], "Newer YMusic")

    def test_progress_bar_clean_title_and_history_layout(self) -> None:
        with patch("app.modules.functions.ENV_VARS.LISTENBRAINZ_USERNAME", "SahooShuvransu"), \
             patch(
                 "app.modules.functions.ListenBrainzAPI.get_playing_now",
                 return_value={
                     "payload": {
                         "listens": [
                             {
                                 "listened_at": 1700000000,
                                 "track_metadata": {
                                     "track_name": "JAWNY - Honeypie (Official Video)",
                                     "artist_name": "JAWNY",
                                     "additional_info": {
                                         "duration_ms": 180000,
                                         "release_mbid": "mbid-1",
                                     },
                                 },
                             }
                         ]
                     }
                 },
             ), \
             patch(
                 "app.modules.functions.ListenBrainzAPI.get_recent_listens",
                 return_value={
                     "payload": {
                         "listens": [
                             {"track_metadata": {"track_name": "Track Two", "artist_name": "Artist B"}},
                             {"track_metadata": {"track_name": "Track Three", "artist_name": "Artist C"}},
                         ]
                     }
                 },
             ), \
             patch("app.modules.functions.ImageLoader.load_base_64_image_from_url", return_value="AAAA"):
            resp_prog = self.client.get("/?provider=listenbrainz&progress=true&clean_title=true")
            self.assertEqual(resp_prog.status_code, 200)
            self.assertIn(b"progress-track", resp_prog.data)
            self.assertIn(b"Honeypie", resp_prog.data)
            self.assertNotIn(b"(Official Video)", resp_prog.data)

            resp_hist = self.client.get("/?provider=listenbrainz&layout=history&clean_title=true")
            self.assertEqual(resp_hist.status_code, 200)
            self.assertIn(b'height="236"', resp_hist.data)
            self.assertIn(b"history-list", resp_hist.data)
            self.assertIn(b"Track Two", resp_hist.data)
            self.assertIn(b"Track Three", resp_hist.data)

            resp_ym = self.client.get("/?provider=listenbrainz&source=ymusic")
            self.assertEqual(resp_ym.status_code, 200)
            self.assertIn(b"#FF1E42", resp_ym.data)

            resp_nuc = self.client.get("/?provider=listenbrainz&source=nuclear")
            self.assertEqual(resp_nuc.status_code, 200)
            self.assertIn(b"#38BDF8", resp_nuc.data)


if __name__ == "__main__":
    unittest.main()
