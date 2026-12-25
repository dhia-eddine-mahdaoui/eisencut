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
