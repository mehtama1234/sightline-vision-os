from __future__ import annotations

import re
from pathlib import Path

STUDIO_CONFIG = Path(__file__).resolve().parents[2] / "docker" / "studio.conf"


def test_static_frontend_proxies_do_not_require_gateway_temp_storage() -> None:
    config = STUDIO_CONFIG.read_text(encoding="utf-8")

    for route, upstream in (("vision", "sightline-web"), ("graphics", "lumen-web")):
        match = re.search(rf"location /{route}/ \{{([^}}]+)\}}", config)
        assert match is not None, f"missing /{route}/ gateway location"
        location = match.group(1)
        assert "proxy_buffering off;" in location
        assert f"proxy_pass http://{upstream}/;" in location
