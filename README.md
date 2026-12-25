<p align="center"><img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/src/eisencut/ui/mark.svg" width="64" alt=""></p>
<h1 align="center">Eisencut</h1>
<!-- mcp-name: io.github.dhia-eddine-mahdaoui/eisencut -->
<p align="center"><b>Give Claude a song and some footage. Get a finished music video.</b><br>Eisencut finds the beats, watches every shot, cuts, colours and renders the edit on your own computer,<br>and hands you a real timeline to change whatever you like.</p>
<p align="center"><a href="https://pypi.org/project/eisencut/"><img alt="PyPI" src="https://img.shields.io/pypi/v/eisencut?label=PyPI"></a> <a href="https://www.npmjs.com/package/eisencut"><img alt="npm" src="https://img.shields.io/npm/v/eisencut?label=npm"></a> <a href="https://glama.ai/mcp/servers/dhia-eddine-mahdaoui/eisencut"><img alt="Eisencut on Glama" src="https://glama.ai/mcp/servers/dhia-eddine-mahdaoui/eisencut/badges/score.svg"></a></p>

<p align="center"><a href="https://github.com/dhia-eddine-mahdaoui/eisencut/releases/download/v0.5.0/eisencut.mp4"><img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/docs/img/app.webp" width="800" alt="Eisencut in 38 seconds: a title behind a character, the Studio, a cut through an eye, cuts on the beat, a lyric video, a reference edit rebuilt, and one edit in several screen shapes"></a></p>
<p align="center"><sub>Cut, animated and rendered with Eisencut. <b><a href="https://github.com/dhia-eddine-mahdaoui/eisencut/releases/download/v0.5.0/eisencut.mp4">Watch it with sound</a></b></sub></p>

## Try it

```
pip install eisencut
eisencut studio
```

Add a song and a folder of clips, then press **Auto edit**. To let Claude direct instead:

```
claude mcp add eisencut -- eisencut mcp
```

> *Make a 30 second edit from the clips in this folder on song.mp3. It is about leaving home. Quiet until the drop.*

It is free and needs no account. Your videos stay on your computer; when Claude directs, it sees small contact sheets of them.

## Edits it made

<p align="center"><img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/docs/img/showcase.webp" width="720" alt="Short pieces of six edits, each in its own style"></p>
<p align="center"><sub>Six edits, each in a style invented for it. No template was used. <a href="#credits">Credits</a></sub></p>

## What it can do

### Cut to the music

It finds the beats, bars, drops, quiet moments, sections and mood of a song, and measures every shot: light, colour, movement, sharpness and faces. The rhythm, colours, words and transitions are then made up for that edit, not picked from a list. When an idea needs a transition that doesn't exist, Claude can write it.

### Put words behind people

<p align="center"><img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/docs/img/behind.webp" width="640" alt="Titles standing behind the people in three edits"></p>

It cuts the person out, finds the place where the title can still be read, and fixes it to the scene. If the shot has no room or the cut-out isn't clean, the words stay in front.

### Make one like this

<p align="center"><img src="https://raw.githubusercontent.com/dhia-eddine-mahdaoui/eisencut/main/docs/img/like-this.jpg" width="800" alt="Four moments of a reference edit above the same moments rebuilt by Eisencut"></p>
<p align="center"><sub>Above: a reference edit. Below: the same edit rebuilt from the film, with the original's cuts, pace and colours read from the video</sub></p>

Give it a finished edit that you like. It reads the cuts, pace, words and colours, then rebuilds it from your own footage: as close as the material allows, or sadder, brighter, about someone else, however you ask.

### Make lyric videos

Give it the words with their times, or let it listen for them. Each line gets its own layout and moves with the voice, over video, photos or plain colour.

### Join shots by what is in them

Into an eye and out in another place. A person who leaves one shot and lands in the next. There are only a few of these per edit, and only where the pictures suit them.

### And finish the job

- **Checks its own work.** It frames every shot on its subject, evens out exposure, keeps words readable, limits flashes, and looks over the result before you see it.
- **Uses the sound of the footage when it helps**: a spoken line where the song is quiet, or a crash on the beat.
- **Makes every shape.** Landscape, phone, square, portrait or cinema, with every shot framed again and all words laid out again.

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

You need a graphics card or chip with OpenGL 3.3, which nearly every computer has, and 64-bit Python 3.10 or newer. ffmpeg is included.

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

<details>
<summary>Updates</summary>

Eisencut looks for a new version once a day, tells you, and installs it the next time you start it. In **Settings** you can have it only tell you, or never look. `eisencut update` does it at once. Every download is checked against its checksum, and if a new version does not start, the old one comes back.

</details>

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

Measured with version 0.5.0 on a six-core i5-10400T with a GeForce MX330, an entry-level graphics chip:

| | |
|---|---|
| Rendering a final 1080p video, with motion blur, grain and effects | 48 frames a second |
| Studying a 10 minute 1080p film | 51 seconds |
| Studying a 70 minute 720p film | just under 2 minutes |

Cutting people out takes longer. A new 21 second edit with many of them took about three and a half minutes from raw footage to finished file.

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

The pictures on this page come from [Sintel](https://durian.blender.org), [Tears of Steel](https://mango.blender.org) and [Big Buck Bunny](https://peach.blender.org), © Blender Foundation, [CC BY](https://creativecommons.org/licenses/by/3.0/), cut and coloured; from NASA; from *Steamboat Bill, Jr.* (1928); and from paintings in the public domain. The photos in the lyric part come from [Lorem Picsum](https://picsum.photos), which serves pictures from [Unsplash](https://unsplash.com/license). The music in the app video is *Digital Lemonade* by Kevin MacLeod ([incompetech.com](https://incompetech.com)), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The fonts are under the [Open Font License](src/eisencut/fonts/licences). Speech is found with [Silero VAD](https://github.com/snakers4/silero-vad) ([MIT](src/eisencut/voice-licence.txt)).

[MIT](LICENSE) © Dhia Eddine Mahdaoui
