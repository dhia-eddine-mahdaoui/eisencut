<p align="center"><img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/src/eisencut/ui/mark.svg" width="64" alt=""></p>
<h1 align="center">Eisencut</h1>
<!-- mcp-name: io.github.dhia-eddine-mahdaoui/eisencut -->
<p align="center">A video editor that Claude can direct.<br>It hears the song, reads the footage, invents a style for that edit, cuts on the music and renders on your graphics card.<br>You can take over at any moment in a real timeline.</p>
<p align="center"><a href="https://pypi.org/project/eisencut/"><img alt="PyPI" src="https://img.shields.io/pypi/v/eisencut?label=PyPI"></a> <a href="https://www.npmjs.com/package/eisencut"><img alt="npm" src="https://img.shields.io/npm/v/eisencut?label=npm"></a> <a href="https://glama.ai/mcp/servers/dhia-eddine-mahdaoui/eisencut"><img alt="Eisencut on Glama" src="https://glama.ai/mcp/servers/dhia-eddine-mahdaoui/eisencut/badges/score.svg"></a></p>

<p align="center"><a href="https://github.com/dhia-eddine-mahdaoui/eisencut/releases/download/v0.3.2/eisencut-app.mp4"><img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/docs/img/app.webp" width="800" alt="The app in 38 seconds: a song, some footage, one click, a finished edit, then trimming, grading, transitions and export"></a></p>
<p align="center"><sub>This video was cut with Eisencut. <a href="https://github.com/dhia-eddine-mahdaoui/eisencut/releases/download/v0.3.2/eisencut-app.mp4">Watch it with sound</a></sub></p>

## Edits it made

<p align="center"><img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/docs/img/showcase.webp" width="720" alt="Short pieces of six edits, each in its own style"></p>
<p align="center"><sub>Six edits, each in a style invented for it. No template was used. <a href="#credits">Credits</a></sub></p>

<p align="center"><img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/docs/img/behind.webp" width="640" alt="Titles standing behind the people in three edits"></p>
<p align="center"><sub>Titles behind people, cut out, placed and fixed to the scene by the app itself</sub></p>

## What it does

- **Hears the song.** Beats, bars, drops, breaths, sections, key, mood and, if you want, the sung words with their timing.
- **Reads the footage.** Every shot is found and measured: light, colour, movement, camera, sharpness, faces, black bars. A 70 minute film takes about a minute and a half.
- **Invents a style.** Cutting rhythm, colour, type, transitions and accents are built from the song, the pictures and the idea. Claude can write new transitions and effects as shaders when the idea needs one.
- **Learns from a video you like.** Give it a finished edit and it reads the cuts, pace, words and colours, then rebuilds it from your own footage: as close as the material allows, or sadder, brighter, about someone else, however you ask.
- **Makes transitions out of the pictures.** Into an eye, from one matching face to the next, a figure that leaves one shot and lands in another. A few per edit, and only where the shots suit them.
- **Uses the sound of the footage, when it helps.** A spoken line where the song is quiet, a punch or a crash on the beat, but only when what is heard is also seen. Often it adds nothing.
- **Puts words behind people.** Titles, giant words and short sung lines go behind whoever is on screen, fixed to the scene, when the shot leaves room and the cut-out is clean. Otherwise they stay in front, where they can be read.
- **Finishes the job itself.** It frames every shot on its subject, balances exposure, keeps words readable, hides cuts in movement, limits flashes, and reviews its own work before you see it.
- **Gives you the timeline.** Everything it makes is an ordinary project that you can move, trim, restyle and undo.
- **Works in any shape.** Landscape first, then phone, square, portrait or cinema versions, with every shot framed again and every line of words laid out again.

## The Studio

![The Studio: library, viewer, inspector and timeline](https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/docs/img/studio.jpg)

Library, viewer, inspector and timeline, the way professional editors expect them, with previews of every transition, effect, look and title made from your own footage. Press **Auto edit** for a first version, then change whatever you like.

<img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/docs/img/export.jpg" width="520" align="right" alt="The export window">

**Export** has ready-made settings for YouTube, TikTok, Reels, WhatsApp, Discord and other editors, and all of the details underneath:

- H.264, H.265, ProRes, WebM, GIF, WAV, MP3
- several shapes in one go
- up to 4K, drawn again rather than enlarged
- quality, bitrate, or a largest file size
- frame rate, a part of the edit, sound and loudness

<br clear="right">

## Install

You need a graphics card or chip with OpenGL 3.3, which nearly every computer has, and an ordinary 64-bit Python, 3.10 or newer. ffmpeg is included.

With Python:

```
pip install eisencut
eisencut studio
```

Or with Node, which sets up everything in `~/.eisencut` the first time:

```
npx eisencut studio
```

`eisencut doctor` tells you whether your computer is ready. The models that find people and faces are downloaded the first time they are needed (180 MB, once). One extra is optional: `pip install faster-whisper` lets it read sung lyrics.

It is developed and tested on Windows. The same code runs on Linux and macOS, where only the automatic tests have run so far.

### Updates

Eisencut looks for a new version once a day, tells you, and installs it the next time you start it. In **Settings** you can have it only tell you, or never look. `eisencut update` does it at once. Every download is checked against its checksum, and if a new version does not start, the old one comes back.

## Use it

**By hand**

```
eisencut studio
```

**With Claude Code**

```
claude mcp add eisencut -- eisencut mcp
```

Then say what you want, for example: *Make a 30 second edit from the clips in this folder on song.mp3. It is about leaving home. Quiet until the drop.* Claude looks at the footage, decides on an idea, directs the edit, checks it and renders it. Keep the Studio open beside it and you see each change as it happens. For the skill, copy [`skills/eisencut`](skills/eisencut) to `~/.claude/skills/`.

Any other MCP client works too: the command is `eisencut mcp`.

**From the command line**

```
eisencut make song.mp3 clips/ -l 30 -o edit.mp4
eisencut render eisencut-project --also phone,square --set format=h265
```

## Speed

The study of the footage, optical flow, compositing and encoding are written in Rust and GLSL. On a laptop-class i5-10400T with a GeForce MX330:

| | |
|---|---|
| Preview | about 100 frames a second |
| Final 1080p with motion blur, grain and effects | 27 to 50 frames a second |
| Studying a 70 minute 720p film | 92 seconds |
| Studying a 10 minute 1080p film | 34 seconds |
| Changing the shape of a finished edit | under 4 seconds |

Python directs and talks to Claude; it does not touch the pixels of a render.

## How it works

1. `song.py` finds the beat grid, the structure and the mood.
2. `study.rs` measures the footage, shot by shot.
3. `invent.py` builds a style, and `director.py` turns the idea (a *treatment*) into a plan with exact times.
4. `polish.py` repairs what an editor would notice: framing, exposure, words over faces, cuts that fight the movement.
5. `engine.rs` draws it with OpenGL and sends it to ffmpeg. `review.py` checks the result.

The plan is a readable JSON file. [`guide.md`](src/eisencut/guide.md) describes all of it, and it is also what Claude reads before it starts.

## Develop

You need [Rust](https://rustup.rs).

```
pip install maturin pytest
maturin develop --release
pytest
cargo test --no-default-features
```

`tools/transition_lab.py` runs every transition over difficult pairs of pictures and reports blank frames, grey veils and jumps.

## Good to know

- Use footage and music that you have the right to use. Eisencut does not check.
- Your footage and projects stay on your computer. The Studio listens on `127.0.0.1` only. The only things Eisencut fetches are the models and, once a day, the number of the newest version; you can turn that off. With an assistant, the contact sheets it looks at are sent to that assistant.
- Flashes are limited to three a second, but fast edits can still trouble people with photosensitive epilepsy.

## Credits

The pictures on this page come from [Sintel](https://durian.blender.org), [Tears of Steel](https://mango.blender.org) and [Big Buck Bunny](https://peach.blender.org), © Blender Foundation, [CC BY](https://creativecommons.org/licenses/by/3.0/), cut and coloured; from NASA; from *Steamboat Bill, Jr.* (1928); and from paintings in the public domain. The music in the app video is *Digital Lemonade* by Kevin MacLeod ([incompetech.com](https://incompetech.com)), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The fonts are under the [Open Font License](src/eisencut/fonts/licences). Speech is found with [Silero VAD](https://github.com/snakers4/silero-vad) ([MIT](src/eisencut/voice-licence.txt)).

[MIT](LICENSE) © Dhia Eddine Mahdaoui
