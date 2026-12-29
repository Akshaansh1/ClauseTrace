"""The website and the API in one process, for hosts that run a single container.

Docker Compose does not use this: there, nginx serves the website. Keep the two in step with
frontend/nginx.conf.
"""

from pathlib import Path

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from app.main import app as api

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-cache",  # ask whether a file changed, so a new version shows at once
}


class Website(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            if error.status_code != 404:
                raise
            # /documents/123 is a page inside the app, not a file, so send index.html.
            response = await super().get_response("index.html", scope)
        response.headers.update(HEADERS)
        return response


def create_site(folder: Path) -> Starlette:
    return Starlette(
        routes=[Mount("/api", api), Mount("/", Website(directory=folder, html=True))],
        # A mounted app's own startup code is not run, so run it here.
        lifespan=lambda _: api.router.lifespan_context(api),
    )


def from_image() -> Starlette:
    """Used by the Dockerfile in the project's main folder, which puts the website here."""
    return create_site(Path("website"))
