# How to direct an edit with Eisencut

You are the editor. The tool hears the song, measures the footage and renders; taste, story and every final choice are yours. An edit with no treatment is only well-cut footage; your idea makes it a film.

## Working order
1. `open_project` with a folder, a song and footage or images. If the user gave a finished edit to follow, read the section "Make one like this" first.
2. `look_at_footage`, every page. Use `look_at_shot` for the handful of moments that matter, to read exact source times.
   `listen_to_footage` lists what can be heard in it: spoken lines, with their words when the film has subtitles or speech recognition is installed, and the few noises that belong to something you can see. One good line can carry a whole edit.
3. Decide the idea in one sentence: who is it about, what changes, what is the last image?
4. Ask the user only for what you cannot decide: no song or footage, a name or line that must appear, or two opposite directions that are equally good. Otherwise choose, and say what you chose.
5. `direct` with a treatment. One call gives a finished edit: cuts on the music, designed transitions, accents, sound, and automatic repairs. Look at the sheet it returns.
6. `critique`, and `watch` around the drop and any cut you are unsure of. Change only what is wrong, with `edit_plan` (then `polish`) or a better treatment. A good treatment needs no more than one small round.
7. `render`, then `render_status`. Preview first if the user wants to approve it. The section on export has the formats and settings.

## The treatment
You decide meaning; the tool decides milliseconds. Never compute cut times yourself.

```json
{"idea":"She raises a dragon, loses it, hunts for years, and kills the one that was hers",
 "style":"hard", "length":38,
 "acts":[
  {"name":"small","pace":"slow","look":"gilded","lines":["he was small enough to carry"],
   "shots":[{"shot":"83ca.41","at":200.6},"83ca.44"]},
  {"name":"hunt","on":"drop","look":"midnight",
   "shots":[{"shot":"83ca.120","at":542.6},{"shot":"83ca.131","at":571.4,"words":"hunt"},{"shot":"83ca.90","cut":"portal"}]},
  {"name":"truth","pace":"slow","look":"faded","lines":["it was him."],"shots":["83ca.160"]}]}
```
- **style**: say how this edit should feel, in your own settings (next section). Whatever you leave out is invented from the song, the footage and `seed`, so no two edits come out alike. A bare word is only a push in one direction: `hard`, `cinematic`, `dreamy`, `collage`, `night`, `clean`, `auto`.
- **length** seconds; `start` seconds into the song (leave out: it finds the best stretch, with the drop inside); `order`: `"story"` keeps footage order when you name no shots; `title` (goes, huge, behind the person in the shot that suits it best); `big_words` giant words behind people, each put on a strong moment of the music over a picture that shows what it says; `look` for the whole edit; `lyrics` how the song's words are used (below); `text: false` for a picture without any words.
- **acts** in order. `on: "drop"` pins that act to the drop: put the strongest image first in it. `pace` slow or fast overrides the music; `bars` fixes a length; `look` a preset or settings; `cut` how the act begins; `rhythm` your own cutting pattern in beats, for example `[2,0.5,0.5,1]`, repeated through the act; `fx` an effect over the act; `lines` short sentences shown one after another; `voice` a spoken line from the footage heard over the act: its id, a list of ids, or `{src, from, to}` in source seconds.
- **shots** in order: an id, or `{shot, at, words, cut, look, focus, zoom, speed, move, subject, note, hear}`. `hear: true` lets this shot be heard: the line spoken nearest to `at`, in sync, running on under the next pictures; without a line, the shot's own sound. `at` is the source second of the *moment itself* (the blade landing, the eyes opening): it will land just after the cut, slowed on the peak. `words` is one or two words, giant, behind the figure.
- How many shots: about 2 per second in fast acts, 1 per 2-3 seconds in slow ones. Too few are repeated from new moments or closer framings; too many are left out and reported in `notes`.
- An act without `shots` is filled automatically from the footage.

**Words of the song.** They need times: `open_project(lyrics=...)` takes a .lrc or .srt file, the timed text itself, or `"auto"`.
- `lyrics: "few"` shows a handful of whole phrases: the hook, a line that comes back, the last words before the drop. Never while somebody speaks or a title is up. `"video"` makes a lyric video: every line, word by word as it is sung, in one system of type whose layouts change with the sections of the song. `"off"` ignores them. Left out, the edit takes a few or none.
- `words: [{"w":"stay","start":12.4,"end":13.1,"line":3}, ...]` in the treatment replaces the song's words, in song seconds.
- In a lyric video choose calm pictures with room in them; the words are the action. A `title` is shown only where nobody sings, and `big_words` are left out.

**When to write nothing.** Most good edits have a title or a line, not both, and many have neither. Write only what the picture cannot say, what is being sung or said, or the name. A word on a random cut is worse than no word.

What makes a treatment good: one main character per edit; acts that contrast (warm against cold, near against far, still against violent); the best image on the drop, the second best last; an image from the first act returning, changed, in the last; at most one giant word every 4 seconds, and lines that say what the pictures cannot.

## Style: invent one, do not pick one
Every edit deserves its own hand. Decide what the *idea* looks like, then state it:

```json
"style":{"drive":0.8,"families":["organic","light"],"palette":["#b3121d","#efe6d2","#0d0a09"],"colour":"mono",
 "fx":{"accent":"paper"},"font":"blackletter","line":"serif-italic","breath":"white","mix":0.2,"cuts":["bleed","ink"]},
"transitions":{"bleed":{"glsl":"vec3 cut(vec2 uv,float p){float n=fbm(uv*4.+seed);float k=smoothstep(n-.1,n+.1,p*1.2);return mix(A(uv),B(uv),k)+col*(1.-abs(2.*k-1.))*.4;}","dur":0.6,"before":0.4}},
"effects":{"paper":"vec3 fx(vec2 uv,float e){vec3 c=S(uv);float g=fbm(uv*vec2(aspect,1.)*90.);return mix(c,vec3(luma(c))*(.85+.3*g),e);}"}
```
- `drive` 0 calm to 1 violent; `families` of cuts: motion, light, violent, plain (graphic, organic and digital are the older, louder ones: only when the idea asks for them); or exact names in `cuts` (fast) and `slow`
- `natural` how much the footage itself is heard: `"off"`, `"fit"`, `"more"`, or `{"lines":1,"hits":0.6,"air":0.5}` (whole spoken lines where the song leaves room, a blow, blade, shot or glass where it is seen, the sound of the place in quiet shots). It is a wish, not a quota: what does not fit the picture and the music is left out, often all of it
- `mix` 0-1 share of short cuts that carry a transition. Most cuts should be plain: 0.1-0.4 reads as professional, more reads as a demo reel
- `palette` two to four colours; `colour` natural, wash, duo, mono, faded, rich; or `looks {quiet, hot, end}` with your own settings
- `craft` the few transitions this edit builds from what is in its pictures, with weights: `{"eye":1.2,"carry":1,"match":0.8}`; `[]` for none. They go to the drop, to new sections and to strong hits, and only where the pictures have what they need. Left out, every edit picks three or four of its own
- `phrases` your own cutting patterns: `{"name":[[beats, cut, {"ramp":1}], ...]}` with `weights`. Options: `ramp` slow on the peak, `same` stay and step closer, `panes: 3` split screen, `flat` figure on a flat colour
- `font`, `line`, `word {...}` for the giant words, `text {...}` for the lines (any text setting)
- `fx {accent|quiet|end|all: effect}`, `drop` the accents on the drop, `accent` for the other hits, `breath` black, white, still, none, `bars` true or a height, `flat` colours, `moves`, `camera`, `shutter`, `dirt` 0-1.3, `light` highest average brightness, `pace`, `hits` amount of accents, `dark`, `build`
- `seed` on `direct`: same treatment, another hand. Try one or two when the first is right in story but not in feeling.

**Write the transition the idea needs.** `transitions` are GLSL: `vec3 cut(vec2 uv, float p)` with `A(uv)` the old picture, `B(uv)` the new one, `p` 0 to 1. `effects` are `vec3 fx(vec2 uv, float e)` with `S(uv)` the picture and `e` the amount. Transitions also have `fold(uv)`, `cam(uv, centre, shift, scale, turn)`, `go(p)` (one curve through the cut) and `mid` (where the cut lies in `p`); with `"figure":1` (the leaving shot), 2 (the arriving) or 3, `FA(uv)` and `FB(uv)` are the cut-out figures (`.a` is the shape), and with `"clean"` in the same way `WA(uv)` and `WB(uv)` the worlds without them. An effect with `"figure":1` has `F(uv)`. Both have `t`, `seed`, `aspect`, `at`, `col` (the first palette colour unless the cut names a `color`), `hash`, `noise`, `fbm`, `luma`; transitions also `dir` and `amount`. `before` is the share of the transition that lies before the cut. Fire that eats the frame, rain on glass, a page turning, a heartbeat: write what the song sounds like. Then `watch` it at three points.

## What makes these edits work (measured on professional ones)
- **The music decides.** 60-90% of hard changes sit within 60 ms of a beat, half beat or drum hit. Fast parts change every 0.3-0.5 s; there are still holds of 2-5 s. Contrast between the two is the whole trick.
- **Breathe before the drop.** 0.2-1 s of black or stillness right before it (the riser lands there), then the strongest image exactly on the drop.
- **Cuts hide in movement.** `whip`, `push`, `roll` and `spin` leave fast and arrive slowly. Continue the direction things already move in. Two or three moves in a row, then a plain cut.
- **People carry the cut.** `carry` lets the next figure rise in front of the old scene before its own world opens; `stay` keeps the figure while the world behind it changes; `become` turns one person into another in the same place; `match` holds the eyes still from face to face. One or two of these in half a minute are worth more than ten effects.
- **Impact frames.** One or two frames of `negative`, `ink` or `edge` exactly on a hit. Never more than three flashes in a second.
- **Go through things.** `eye` dives into a pupil (or a lens, a wheel, a tunnel) with the next scene already reflected in it; `eyeout` comes back out of one; `through` enters the silhouette of a person. Leave `at` out: eyes and figures are found and followed.
- **Speed is emotion.** Race into the action, drop to 0.3-0.5 on the peak, release. `speed: [[0,2.4],[0.3,2.0],[0.45,0.35],[1,0.6]]`.
- **Words are pictures.** Big condensed words behind the subject (`layer: behind`, `fit: frame`), arriving on the syllable. One idea on screen at a time. Mix sizes: huge, then small and quiet.
- **One world of colour.** Choose one look and two or three colours; change it only when the music changes section. Neighbouring shots should match, or clash on purpose.
- **Rhyme.** Bring an image back changed (closer, slower, inverted) at the end.
- **Restraint.** If everything hits, nothing does. Verses need plain cuts and slow pushes.

## Make one like this
Someone gives you a finished edit and wants the same one from their own material, or something inspired by it. It takes three calls, not an afternoon.

1. `study_reference(path)`. Read the first picture like a storyboard: shots are numbered in order, the words are on them. Read the second for how changes are made. If the edit fills only part of the picture (a reaction video, a phone screen), pass `area`.
2. Only for what you cannot read there: `look_at_reference(start, end)`, for the exact words, their boxes (the yellow ticks on the sides are tenths) and for a change marked `mask` or `complex`. Two or three looks are enough for most edits. Take several words per look.
3. `recreate(...)`. Shots that are in the project's footage are found to the frame, with speed, framing and grade. Look at the picture that comes back, the reference above and the new edit below, and correct in one round with the settings below or `edit_plan`. Then `render`.

**One to one.** Give all the material you have to `open_project` (films, clips, images), then `recreate()` with `words`. The sound is the reference's own, so music, effects and voices match exactly. Whatever is not in the footage gets the closest shot by behaviour; **you** know better what belongs there: say so with `shots`. Without any footage, or with `missing: "reference"`, the pictures come out of the reference itself, words included, so do not write those words again.

**Inspired by it.** Decide what stays (structure, rhythm, words, colour) and what changes, then use the same call:
- `feeling`: "sadder, much darker", "happier, brighter", "slightly calmer". Words: sadder happier brighter darker calmer wilder warmer colder softer harder colourful monochrome dreamier. Or numbers from -1 to 1 for `light colour warmth contrast energy glow`.
- About someone else: `about: [ids of their shots]` lets only those stand in; `shots: {"12": {"shot": "83ca.41", "at": 200.6}}` places the ones that matter, with `focus`, `zoom`, `speed` if needed. Match what each shot *does* in the reference (the look back, the hit, the last close-up), not only its framing.
- Other words, or none: change or leave out `words`. Another alphabet of shapes: other `font`, `in`, `out`, `layer`, `stretch`, `tilt`.
- Another song: give it to `open_project` and use `sound: "song"`. The same recording is lined up by itself; another song gets the cuts moved onto its beats and the drop on the drop.
- Another order: `order: [5, 6, 1, 2, ...]`. Another screen: `width`, `height`.
- Everything after that is a normal plan: `edit_plan`, `watch`, `critique` and `compare_with_reference` work as always.

`words` entries: `{"text": "HONEY\nDRIPPING", "from": 7.4, "to": 8.6, "box": [0.1, 0.12, 0.8, 0.7], "font": "wide", "in": "rise"}` plus any text setting. The box is what the letters fill, without glow. The moment every single word appears, the size, the width and the colour are measured from the picture, so times only need to be right to about a third of a second. Leave `box` out to place it yourself. Use `layer: "behind"` when the figure covers the letters.
Layered scenes: some edits are not made of shots but of things on a stage: a heart in front of a wall of paintings, a picture on newspaper, honey running over a word. `recreate` gives such a shot one picture. Build it as the reference does with `pictures` (see the plan), from the material you have: look closely at the frames, list what lies on what, then place each thing with its `pos` and `size` read from the ticks, its entrance and its movement.
`cuts`: `{"17": "subject", "24": {"type": "portal", "at": [0.5, 0.4], "dur": 0.5}}`, for the changes the reader calls `mask` or `complex`, from the list of cuts below or one you write in `transitions` afterwards.

## The plan
Times are seconds from the start of the edit. Clips must meet exactly.

```json
{"size":[1920,1080],"fps":30,"look":"cinema","match":0.5,"shutter":0.75,
 "song":{"path":"song.mp3","start":104.3,"end":134.8,"fade_in":0.5,"fade_out":1.2,"mute":[[10.9,11.4]]},
 "bars":[[0,0.12],[11.4,0.12],[11.6,0]], "camera":{"handheld":0.15}, "loudness":-14, "transitions":{}, "effects":{},
 "clips":[], "text":[], "hits":[], "sfx":[]}
```

**Clip**: `id, src (or shot id), in (source seconds), start, end`
- `speed` number, or `[[position 0-1, speed], ...]`; `reverse`; `hold: true` keeps drawn-on-twos animation crisp
- `focus [x,y]` what to keep in frame, `zoom`, `rotate`, `fit` cover or contain
- `move` `{type: push|pull|left|right|up|down|tilt|drift|still|dolly|orbit|layers, amount: 0.02-0.3, ease: linear|in|out|inout|expo}`; the last three need `"depth": 0.01` and a clear figure: `dolly` keeps its size while the world falls back, `orbit` goes round it (`dir`), `layers` flies in, amount about 0.12, or your own path `{keys: [[position 0-1, x, y, scale, turn in degrees], ...]}`
- `cut` (how we get INTO this clip) `{type, dur, dir: left|right|up|down, at:[x,y], amount, color}`
  - camera: whip, push, pull, roll, zoom (rush through), swoop (dives in a curve). `at` aims in the leaving shot, `to` in the arriving one
  - through: eye, eyeout, through (the silhouette of a person)
  - people: carry, stay, become, pass (crosses close to the camera), layers, match (the eyes stay in place)
  - light: flash, dip (through black), breath (sinks and blooms), burnout (the world burns away behind the figure), burn, leak, defocus, dissolve, negative
  - classic: spin, drop, shake, subject, luma, ink, portal, iris, slices, wipe, glitch, blinds, echo, halftone, liquid, mirror, mosaic, scan, shatter, strip, stripes, swirl, tear, tiles. These date an edit, so only on purpose
  - and any you write in `transitions`. Those of `through` and `people`, and `burnout`, look at the pictures when the plan is saved; where an eye or a clean figure is missing, a plainer one is shown and the log says so
- `fx` an effect on the clip: a name, `{type, amount, color}` or a list. crt, halftone, kaleido, mirror, pixel, poster, print, sketch, thermal, tint, trail, vhs, wave, outline, backlight, ghosts, cutout, or your own from `effects`. The last four work round a figure: a line of light, light breaking round it, copies behind it, its world gone dark
- `subject` `{bg: dim|duo|"#hex", bg_amount, bg_blur 0-3, rim, rim_color, model: general|anime}` treats the background separately from the character
- `look` overrides for this clip, for example `{"preset":"crimson"}` or `{"ex":0.4,"sat":0.8}`
- `panes` split screen: `[{src, in, rect:[x,y,w,h], at (seconds after clip start), from: up|down|left|right|none, focus, zoom, look}]`
- `sound` 0-1 plays the clip's own audio, slowed and raced together with its picture, and ducks the song by `duck` (0 silences it, 1 leaves it); `src: null, color: "#000000"` is a plain card
- `allow_cuts`, `repeat_ok` silence the critic when it is deliberate

**Text**: `text, start, end, font, size (capital height, 0-1 of frame), pos [x,y], align`
- fonts: anton, bebas, narrow, heavy (loud); light (quiet); wide, wide-italic (cinematic); serif, serif-italic, serif-light (emotional); roman (epic); blackletter; sans; or a font file path
- `fit: "width"` or `"frame"` stretches it; `"block"` makes every row fill `width` (0-1), so rows of few letters become huge: the tight stack of modern edits; `stretch [x,y]`, `tracking`, `leading`
- `styles {"word number from 0": {font, size (times the text's), fill, hollow, upper}}` sets single words apart: one word in colour, a small italic leading into a huge word
- `solid` 0-0.2 gives letters thickness (`side` its colour), best with `tilt`; `echo` 1-4 outlined copies above and below; `travel` rows running against each other
- `spread` slow widening, `sheen` light running over, `jitter` 0-1 loose letters, `past` 0-1 how bright sung words stay, `pulse [t, ...]` with `kick` the beats it answers to
- `in` / `out` a name or `{type, dur, stagger, dir}`. In: focus (a ghost that sharpens), sweep, lift (up from behind its own line), turn, swing, dive (past the camera), emerge, stretch, pop, slam, letters, blur, track, flicker, whip, rise, drop, scatter, type, fade, cut. Out: burn, sink, blur, fade, whip, zoom, scatter, track, flicker, cut. Prefer the first ones; type, drop and scatter need a reason
- `words: [t, ...]` start time of each word, for lyrics. `fill` colour or `[top, bottom]`, `accent {"word number": colour}`, `outline`
- `blend` normal, light, glass (picture shows through, brighter), difference; `glow` 0-1.5, `glow_color`, `shadow`
- `layer: "behind"` puts it behind the person; `ghost` 0-1 continues its outline in front of them, so a word that is covered further can still be read. `{"op":"behind","index":0}` looks at the picture, finds the size and place where they overlap best, and fixes the word to the scene (`pin`, measured; do not write it yourself); `tilt [x,y,z]` degrees, `sway`, `follow` 0-1 (how much it moves with the camera)

**Pictures** float over the clips: photos, paintings, video, cut-out objects and people, as many as you like. This is how collages, walls of frames, things flying past, a face next to its name, a cut-out on a coloured card and other layered scenes are made. For a scene made only of them, put a plain card under it (`{"src":null,"color":"#0a0a0a"}`).
- `src` (or `shot`), `start, end` in seconds of the edit, `in, speed, reverse` for video, `crop [left,top,width,height]` in shares of the source
- `pos [x,y]` its middle, `size` its height as a share of the screen, `rotate` degrees, `turn [left-right, up-down]` degrees in space, `z` distance in screen heights (positive is farther, -1 is almost at the lens), `opacity`, `blur` 0-0.1
- `keys` `[{t, pos, size, rotate, turn, z, opacity, blur, ease}]` with `t` in seconds of the edit: each setting travels from the key before; a key that does not mention it holds it. `ease` inout, linear, in, out, expo
- `enter`, `leave` a name or `{type, dur}`: fade, pop, rise, fall, left, right, up, down, spin, flip, zoom (from the lens), far (from the distance), blur. `float` 0-1 lets it hover
- `key` cuts it out: `"figure"` finds the subject, `"black"` or `"white"` drops that background (smoke, honey, fire, light on black), or a colour such as `"#00ff00"`; `soft` 0-1. Files with transparency need nothing
- `frame` `"gold"`, `"wood"`, `"paper"`, `"plain"` or `{type, width, color}`; `radius` 0-1 round corners; `shadow` 0-1 or `{offset, blur, opacity}`; `glow`, `glow_color`; `look {ex, con, sat, temp}`
- `layer` `"under"` the words (default) or `"over"` them; `follow` 0-1 how much it shakes with the hits
- `group: "wall"` ties pictures together, and `groups: {"wall": {pos, size, rotate, turn, z, opacity, blur, keys}}` moves them as one body in space: pictures at different `z` then pass each other as real things do. Send a camera through a gallery by moving `z` of the group.

**Hits** `{t, type, amount, dur}`: flash, punch, shake, negative, ink (`colors:[dark,light]`), edge, rgb, radial (`at`), glitch, black, dim, flare, strobe, or any effect by name
**Sounds** `{t, type, gain, dur}`: whoosh, impact, boom, riser, reverse, tick, heartbeat, drone, shutter, glitch. `t` is the moment it lands. Keep them under the song (gain 0.1-0.4).
**Sounds from the footage** `{type: "source", as: voice|hit|air|sound, src, in, t, dur, gain, duck, echo}` in the same list: source second `in` is heard at `t`. `gain` 1 is as loud as the song, `duck` how loud the song stays meanwhile (0.26 under a voice). A line may start before its speaker is seen and run on over the next shots; that is what makes it feel cut by hand.
**Looks**: clean, cinema, crimson, midnight, ember, noir, gilded, dream, frost, neon, faded. Settings: ex, con, piv, sat, temp, tint, lift, crisp, hue, shA, hiA, split, d0, d1, d2, duo (map brightness to three colours), bloom, halation, halC, grain, vignette, ca, dust, embers, leak, flare, partC, bars.

## Operations for `edit_plan`
`{"op":"set","id":"c5","values":{...}}` (null removes a setting) · `{"op":"move_cut","id":"c5","to":12.3}` · `{"op":"split","id":"c5","at":12.3,"values":{...}}` · `{"op":"insert","clip":{...}}` (makes room) · `{"op":"delete","id":"c5"}` · `{"op":"swap","a":"c5","b":"c9"}` · `{"op":"text","value":{...}}` · `{"op":"set_text","index":0,"values":{...}}` · `{"op":"behind","index":0}` · `{"op":"picture","value":{...}}` · `{"op":"set_picture","index":0,"values":{...}}` · `{"op":"group","name":"wall","value":{...}}` · `{"op":"hit","value":{...}}` · `{"op":"sfx","value":{...}}` · `{"op":"remove","kind":"hit","from":3,"to":5}` · `{"op":"plan","values":{"look":"crimson"}}` · `{"op":"replace_all","plan":{...}}`

Cut times snap to the nearest beat, half beat or hit within 0.12 s; pass `"snap": false` to place one freely.

## Shapes and export
Make the edit in the shape it will mostly be watched in: landscape 1920x1080 for a screen, 1080x1920 for a phone. Do not default to portrait. For the other shapes do not direct again:
- `render(also: ["phone", "square"])` writes the same edit for other screens, every shot framed again on its subject and every line of words broken again to stay large. The project itself stays as it is.
- `reshape("phone")` turns the project itself, when the person wants to keep working in that shape.

`render(settings: {...})`, everything optional: `format` h264 (plays everywhere), h265 (smaller), prores (for another editor), webm, gif, wav, mp3 · `rate` "quality" with `quality` 1-100, "mbps" with `mbps`, or "fit" with `fit_mb`, the largest file allowed (WhatsApp 16, Discord 10) · `fps` · `speed` fast, balanced, small · `sound` true or false, `sound_kbps`, `loudness` (-14 for the web, -23 for television). `height` can be larger than the edit: 2160 gives 4K, drawn again rather than enlarged. `start` and `end` export a part.

## Working beside a person
`eisencut studio <folder>` opens the same project in a timeline editor. The person sees your changes the moment you make them, and can move, trim and restyle anything. Before you change a plan again, read it with `get_plan`: it may hold their work. Keep what they changed, and change only what they asked for. Every step is a version, so `restore_version` brings any of them back.
