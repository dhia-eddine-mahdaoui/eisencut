"""What the registries read must name this version and this package."""
import json
import re
from pathlib import Path

root = Path(__file__).parent.parent


def test_the_registry_entry_fits_the_package():
    s = json.loads((root / "server.json").read_text("utf8")); p = (root / "pyproject.toml").read_text("utf8"); v = re.search(r'^version = "(.+?)"', p, re.M)[1]; k, = s["packages"]
    assert s["version"] == k["version"] == v and k["identifier"] == re.search(r'^name = "(.+?)"', p, re.M)[1]; assert len(s["description"]) <= 100; assert f"mcp-name: {s['name']} -->" in (root / "README.md").read_text("utf8")
