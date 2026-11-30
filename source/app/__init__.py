import logging
from hashlib import blake2b
from html import escape

from flask import Flask, Response, request

from app.modules.functions import make_about_page, make_svg_widget

logger = logging.getLogger(__name__)

FAVICON_SVG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>
<circle fill='#1ED760' cx='50' cy='50' r='50'/>
<path d='M28 38c16-6 35-4 46 3' fill='none' stroke='#000' stroke-width='6' stroke-linecap='round'/>
<path d='M28 52c16-4 31-2 42 3' fill='none' stroke='#000' stroke-width='6' stroke-linecap='round'/>
<path d='M28 66c13-3 26-2 36 3' fill='none' stroke='#000' stroke-width='6' stroke-linecap='round'/>
</svg>"""


def _truncate(text: str, limit: int) -> str:
    clean = " ".join(text.split())
    return clean if len(clean) <= limit else f"{clean[: limit - 1].rstrip()}…"


def _render_error_svg(
    badge: str,
    title: str,
    subtitle: str,
    detail: str,
    accent: str,
    status: int,
) -> Response:
    safe_badge = escape(_truncate(badge, 24))
    safe_title = escape(_truncate(title, 34))
    safe_subtitle = escape(_truncate(subtitle, 52))
    safe_detail = escape(_truncate(detail, 56))
    error_svg = (
        '<svg width="495" height="160" viewBox="0 0 495 160" xmlns="http://www.w3.org/2000/svg">'
        "<defs>"
        '<linearGradient id="err-bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#0a0f0c"/>'
        '<stop offset="100%" stop-color="#111614"/>'
        "</linearGradient>"
        "</defs>"
        '<rect x="0.5" y="0.5" width="494" height="159" rx="14" fill="url(#err-bg)" stroke="#232c27"/>'
        f'<circle cx="66" cy="80" r="32" fill="{accent}" fill-opacity="0.14" stroke="{accent}" stroke-opacity="0.35"/>'
        f'<path d="M66 64v18m0 7v3" stroke="{accent}" stroke-width="3.5" stroke-linecap="round"/>'
        f'<rect x="118" y="30" width="136" height="22" rx="11" fill="{accent}" fill-opacity="0.16" stroke="{accent}" stroke-opacity="0.4"/>'
        f'<text x="186" y="45" text-anchor="middle" fill="{accent}" '
        'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="10.5" font-weight="700" letter-spacing="0.8">'
        f"{safe_badge}</text>"
        f'<text x="118" y="80" fill="#f8fafc" '
        'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="17" font-weight="700">'
        f"{safe_title}</text>"
        f'<text x="118" y="104" fill="#a1a1aa" '
        'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="12.5">'
        f"{safe_subtitle}</text>"
        f'<text x="118" y="126" fill="#71717a" '
        'font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11">'
        f"{safe_detail}</text>"
        "</svg>"
    )
    resp = Response(response=error_svg, mimetype="image/svg+xml", status=status)
    resp.headers["Cache-Control"] = "no-store"
    return resp


def create_app() -> Flask:
    app: Flask = Flask(__name__)

    @app.after_request
    def add_security_headers(resp: Response) -> Response:
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        resp.headers.setdefault("Access-Control-Allow-Origin", "*")
        return resp

    @app.route("/about")
    def about() -> Response:
        """Display setup instructions as well as the current song."""
        try:
            resp: Response = Response(
                response=make_about_page(),
                mimetype="text/html",
            )
            resp.headers["Cache-Control"] = "s-maxage=1"
            return resp
        except Exception:
            logger.exception("Error loading about page")
            error_html = (
                "<!DOCTYPE html><html><body>"
                "<h1>Unable to Load Showcase</h1>"
                "<p>Please verify server configuration and try again.</p>"
                "</body></html>"
            )
            err_resp = Response(response=error_html, mimetype="text/html", status=500)
            err_resp.headers["Cache-Control"] = "no-store"
            return err_resp

    @app.route("/favicon.ico")
    def favicon() -> Response:
        resp: Response = Response(response=FAVICON_SVG, mimetype="image/svg+xml")
        resp.headers["Cache-Control"] = "public, max-age=86400"
        return resp

    @app.route("/link")
    def link_alias() -> Response:
        """Backward-compatible alias for /about."""
        return about()

    @app.route(rule="/", defaults={"path": ""})
    @app.route(rule="/<path:path>")
    def catch_all(path: str) -> Response:
        """Catch all requests and return the rendered SVG."""
        try:
            svg_body = make_svg_widget()
            etag = blake2b(svg_body.encode("utf-8"), digest_size=16).hexdigest()
            if request.if_none_match.contains(etag):
                not_mod = Response(status=304)
                not_mod.set_etag(etag)
                not_mod.headers["Cache-Control"] = "s-maxage=1"
                return not_mod
            resp: Response = Response(
                response=svg_body,
                mimetype="image/svg+xml",
            )
            resp.set_etag(etag)
            resp.headers["Cache-Control"] = "s-maxage=1"
            return resp
        except (ValueError, TypeError) as exc:
            return _render_error_svg(
                badge="INVALID PARAMETER",
                title="Invalid Banner Parameter",
                subtitle="Check theme, provider, eq_color, or username.",
                detail=str(exc),
                accent="#fbbf24",
                status=400,
            )
        except OSError as exc:
            return _render_error_svg(
                badge="SETUP REQUIRED",
                title="No Music Provider Configured",
                subtitle="Set LISTENBRAINZ_USERNAME or pass ?username=...",
                detail=str(exc),
                accent="#1ed760",
                status=503,
            )
        except Exception:
            logger.exception("Error rendering widget")
            return _render_error_svg(
                badge="PROVIDER ERROR",
                title="Unable to Fetch Playback Data",
                subtitle="Upstream API timed out or rejected the key.",
                detail="Check provider credentials or try ListenBrainz.",
                accent="#f87171",
                status=502,
            )

    @app.route("/health")
    def health() -> Response:
        """Health check endpoint."""
        return Response(response="OK", mimetype="text/plain", status=200)

    return app
