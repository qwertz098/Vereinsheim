"""One way to call another service of the club over HTTP (the mail server, Docs): no proxy from the environment, so
nothing else sees the credentials, and no redirects, which would carry them elsewhere."""

import urllib.request
from typing import Any


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # answered as it is (an error)


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
