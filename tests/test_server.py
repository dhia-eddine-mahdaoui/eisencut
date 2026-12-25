def test_server_lists_its_tools():
    import asyncio
    from eisencut import server
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"editing_guide", "open_project", "look_at_footage", "listen_to_footage", "direct", "edit_plan", "reshape", "watch", "critique", "render"} <= names


def test_guide_names_only_real_things():
    import re
    from pathlib import Path
    import eisencut
    from eisencut import engine, library, project
    g = (Path(eisencut.__file__).parent / "guide.md").read_text("utf8")
    cuts = {*engine.CUTS, *library.CUTS}
    for line in re.findall(r"^  - (?:camera|through|people|light|classic): ([^\n.]+)", g, re.M):
        for w in re.sub(r"\([^)]*\)", "", line).replace("/", ",").split(","):
            assert w.strip() in cuts, w
    fx = re.search(r"your own from `effects`", g) and re.search(r"or a list\. ([a-z, ]+), or your own", g).group(1)
    assert {x.strip() for x in fx.split(",")} <= set(library.FX)
    assert set(re.search(r"`\{type: ([a-z|]+), amount", g).group(1).split("|")) == project.MOVES


def test_the_server_says_which_version_it_is():
    import json, subprocess, sys
    import eisencut
    ask = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}
    p = subprocess.Popen([sys.executable, "-m", "eisencut", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try: p.stdin.write((json.dumps(ask) + "\n").encode()); p.stdin.flush(); assert json.loads(p.stdout.readline())["result"]["serverInfo"]["version"] == eisencut.__version__
    finally: p.kill()
