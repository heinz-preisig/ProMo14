"""Shared test infrastructure.

``GraphClient`` is a ``TestClient`` that injects the session's
``?graph=`` param on mutating calls that don't already name a graph —
mirroring what the real frontends do (``apiFetch``/``withGraph``
appends it to every request).  Writes without ``?graph=`` are rejected
(400) since ``editable_param`` enforcement, so fixtures bind the client
to the artefact their tests edit; reads keep the legacy dataset-wide
default and are left untouched.
"""

from __future__ import annotations

from typing import Optional

import httpx
from fastapi.testclient import TestClient

_MUTATING = {"POST", "PUT", "DELETE", "PATCH"}


def _has_graph(url, params) -> bool:
    if "graph=" in str(url):
        return True
    if params is None:
        return False
    if isinstance(params, dict):
        return "graph" in params
    return any(k == "graph" for k, _ in params)


class GraphClient(TestClient):
    """TestClient bound to an artefact graph IRI for write calls."""

    def __init__(self, *args, graph_iri: Optional[str] = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.graph_iri = graph_iri

    def request(self, method, url, **kwargs):
        if (self.graph_iri and method.upper() in _MUTATING
                and not _has_graph(url, kwargs.get("params"))):
            # httpx *replaces* the URL's query when a params kwarg is
            # passed, so naive injection either loses the session graph
            # (DELETE …?iri=…) or loses URL-embedded params like
            # ?cascade=true.  Merge all three sources into one query.
            u = httpx.URL(str(url))
            extra = kwargs.pop("params", None)
            if extra is not None:
                if isinstance(extra, dict):
                    extra = list(extra.items())
                u = u.copy_merge_params(extra)
            u = u.copy_merge_params([("graph", self.graph_iri)])
            return super().request(method, u, **kwargs)
        return super().request(method, url, **kwargs)
