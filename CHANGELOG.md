# What changed

## 0.5.1

- Recordings of a dark window keep their empty end. Before, it was taken for the black bar of a film and cut off

## 0.5.0

- **Make one like this:** give it a finished video. Eisencut reads its cuts, pace, words and colours, and rebuilds the edit from your own footage and song, as close as the material allows or changed the way you ask. In the window, on the command line and for Claude
- **Transitions made from what is in the picture:** into an eye, from one matching face to the next, a figure that leaves one shot and lands in another, shots taken apart into figure and background. Each edit chooses its own few, and only where the pictures suit them
- **Words with a reason:** one type system per edit, no more words dropped in at random. A few sung lines, or a whole lyric video from a lyrics file or text
- **Footage sounds with a reason:** a blow, a shot or a crash is used only when ear and eye agree, and spoken lines are whole sentences. Often that means none
- **Pictures that float over the edit:** cut out, framed, in space, and moved in groups, with a row of their own on the timeline
- Lighter on the computer: footage is read on the graphics chip where that gives the same pictures, the figure model runs on the graphics card on Windows, and heavy work steps back behind the programs in use. Settings says how much of the processor it may take
- A lyric video uses the part of the song where the words are, and says so when there are none
- On PyPI: `pip install eisencut`

## 0.4.0

- Edits use the sound of the footage: a spoken line where the song is quiet, a blow on the beat, a little of the place under a calm opening. Set how much with `natural`, choose the lines yourself with `voice`, or switch it off in Auto edit
- The Sounds tab lists every spoken line and noise found in your footage, ready to play and add
- Titles and giant words go behind people by themselves, on the shot that suits them best, and move with the scene. Short sung lines do too
- "Behind someone" titles, "Find the best place" and an outline over the part that is covered, in the window
- A cut-out that cannot be trusted is refused, and the words stay in front
- A clip's own sound now stays with its picture in slow motion, speed ramps and reverse; before, it drifted away
- A title that finds no free shot between sung lines is no longer dropped without a word
- Deleting the last title no longer leaves the settings on the right stuck
- Python ends cleanly on Linux: the graphics threads are closed before it goes
- For Claude: `listen_to_footage`, and `behind` in `edit_plan`

## 0.3.3

- After an update the window comes back on its own, connected to the new version

## 0.3.2

- Settings window, with updates: Eisencut looks for new versions, tells you, and installs them when you restart
- Full export settings: H.264, H.265, ProRes, WebM, GIF, WAV and MP3, up to 4K, by quality, bitrate or file size, several shapes at once
- Words break over lines and stay large on phones
- Everything works on computers without the figure model
- The library shows its previews at once and never holds up the viewer
- `eisencut update`, and a starter for Node
- The last image of an automatic edit holds, and shows someone worth ending on
- Picks moments where faces can be seen, stays clear of film titles set wide apart, and leaves out letterboxes on pictures that are already very wide
- Colour sliders for the whole edit now also move shots that have a look of their own
- An update never makes you wait for footage that was already studied
