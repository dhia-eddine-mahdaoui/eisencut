# Eisencut

A video editor that Claude can direct. It hears the song, reads the footage, invents a style for that edit, cuts on the music and renders on your graphics card, and you can take over at any moment in a real timeline.

```
npx eisencut studio
npx eisencut make song.mp3 clips/ -l 30 -o edit.mp4
claude mcp add eisencut -- npx -y eisencut mcp
```

The editor itself is written in Rust and Python. The first start makes a private environment for it in `~/.eisencut/env`, downloads the matching build from [GitHub Releases](https://github.com/dhia-eddine-mahdaoui/eisencut/releases) and checks its checksum. You need Python 3.10 or newer, or [uv](https://docs.astral.sh/uv/), which brings its own.

Pictures, video and documentation: [github.com/dhia-eddine-mahdaoui/eisencut](https://github.com/dhia-eddine-mahdaoui/eisencut)
