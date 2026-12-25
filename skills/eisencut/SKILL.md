---
name: eisencut
description: Make a professional, music-driven video edit from a song and footage or pictures with the Eisencut MCP server. Use when the user wants an edit, AMV, music video, montage, trailer, reel, lyric video, slideshow or recap, wants an existing edit changed, or wants it in another shape or format.
---

# Edit with Eisencut

If the `eisencut` tools are missing, ask the user to run `claude mcp add eisencut -- eisencut mcp` and restart.

1. Call `editing_guide` once per conversation and follow it. It is the whole method.
2. Find the song and the footage in what the user gave you. Ask only if one of them is missing.
3. Look at the footage before deciding anything: `look_at_footage`, then `look_at_shot` for the moments that matter. If people speak in it, or something is struck, `listen_to_footage` too: a line said in the quiet before the drop is worth more than another effect.
4. Decide one idea and a style of its own. Do not reuse the last style, and do not lean on presets. Choose the shape it will be watched in; do not default to portrait.
5. `direct` once with a complete treatment. Study the sheet it returns, then `critique` and `watch` the drop. Fix only what is wrong.
6. `render` with quality `final`. Tell the user what the edit is about, where the file is, and one or two things they might want to change.

When the user has the Studio open, read `get_plan` before every change: it may hold their work.
