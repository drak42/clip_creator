# User guide

Start with the [README](../README.md) for setting up and making your first clip. This page covers the details.

## Watch folder

    .venv/bin/python clip.py watch ~/Movies/ClipDrop

Leave it running and copy videos in. It waits until a video has stopped changing for 30 seconds, so it won't start on a half-copied one. Press Ctrl+C to stop it. It only works while it is running.

What it makes is set by `clip.txt` in the folder:

| Setting | What it does |
|---|---|
| `focus` | what to look for, such as `rc cars` or `person, dog`. Empty picks the liveliest moments |
| `length` | how long the clip should be, in seconds. It is shorter if there aren't enough good moments |
| `moment` | how long each moment lasts, in seconds |
| `clips` | `one` makes a single clip from the videos you add together, `each` makes one for every video |

The titles, `music`, `sound`, `look`, `transition`, `effect` and `for` work as they do in a plan.

Inside the folder's `clips` folder you'll find:

- the finished clips
- a plan for each clip, so you can change the moments or add captions and build it again with `clip.py make`
- `log.txt`, which says what was made, and why if something wasn't

Each video is used once. To use them all again, add `--redo`. If a video couldn't be used, it is tried again when you change the video or `clip.txt`.

Add `--once` to deal with what is there now and then stop.

### Focus

- Use plain words for things you can see: `rc cars`, `horses`, `a red tractor`. Put a comma between different things; any of them counts.
- It is most reliable with everyday things: people, horses, dogs, cats, birds, cows, sheep, cars, trucks, bikes, boats and about 70 others. It can use any other words too, but is wrong more often.
- It finds things best when they are clear and not too small in the picture.
- If nothing matches, no clip is made. If the matches are weak, a clip is made and `log.txt` says it isn't sure.
- It recognises kinds of things, such as a person. It doesn't know who anyone is.
- Allow a few minutes for each batch. Long videos are looked at every 1 to 10 seconds, so a very short moment can be missed.

## Choosing on the page

![The choices on the picking page](media/choices.png)

Everything below can be chosen here, or written in a plan. For a watch folder, put it in `clip.txt`.

## Effects

**Looks** change the colours of the whole clip. The page shows each one on one of your own pictures.

![The seven looks](media/looks.jpg)

**Transitions** are how one moment changes to the next:

| Setting | What you see |
|---|---|
| `cut` | a straight change |
| `fade` | one fades into the other |
| `black`, `white` | a dip to black, or a flash of white |
| `wipe`, `slide`, `circle` | the new moment wipes across, pushes in, or opens from the middle |
| `mix` | fade, slide, circle and wipe in turn |

They last up to half a second and don't change the length of the clip.

**Effects on moments** can be set for one moment, or for every moment with `effect`:

| Effect | What it does |
|---|---|
| `zoom` | moves in slowly |
| `slow` | half speed |
| `slow zoom` | both |
| `fast` | double speed |
| `replay` | plays the moment, then again in slow motion with the caption "Replay". Only for single moments |

A moment's own effect is used instead of the one for every moment. Use `none` to leave a moment alone. A 4 second moment with a replay takes 12 seconds.

Transitions, zooms and vintage take longer to build. Use `--draft` to try them out.

## Sound and music

A clip can have music, the camera's own sound, both, or neither.

On the picking page, the **Music** list has:

- three tunes made by the script: Upbeat, Calm and Driving
- **your music**, if you have a folder called `music` next to `clip.py`, or used `--music /path/to/folder` when you scanned
- **Another file…**, to type the path to any music file
- **No music**

Press play to listen to the one you've chosen. This doesn't work for **Another file…**. For your own music you can also say where in the song to start.

You can set the same things in the plan:

| You want | Put in the plan |
|---|---|
| A tune the script makes | `music: auto` (upbeat), `music: calm` or `music: driving` |
| Your own music | `music: /path/to/song.mp3` |
| Your own music, from 45 seconds in | the line above, and `music start: 0:45` |
| The camera's sound only | `music: none` and `sound: 100` |
| Music with the camera quietly behind it | `music: auto` and `sound: 30` |
| Silence | `music: none` and `sound: 0` |

- Most sound files work, such as MP3, M4A and WAV. On Windows, write the path as `music: C:\Users\you\Music\song.mp3`.
- Music starts from its beginning unless you set `music start`, repeats if it is shorter than the clip, and fades out at the end.
- The overall loudness is set for you.
- Moments that are slowed down or sped up have no camera sound.
- Listen before you share a clip with camera sound in it. Cameras pick up people talking.
- **Voice-over:** the script can't record one or mix one over music. Open the finished clip in an editor such as Shotcut and add it there.

For YouTube, only use music you have the right to use. The Audio Library in YouTube Studio has free tracks; some ask you to credit the artist.

## Wording

There are four places for words:

| Where | When it shows |
|---|---|
| Title | the first few seconds, bottom left |
| Smaller line | under the title. It needs a title |
| End title | the last few seconds, in the middle |
| Caption | the whole of one moment, top left |

On the picking page, choose from **Choose wording…** or type your own. A caption box suggests wording as you type. An empty box means no words.

To add your own wording to the lists, make a file called `my-wording.txt` in the same folder as `clip.py`:

    [title]
    Sunday crawl

    [caption]
    Winch time

You can use the headings `[title]`, `[subtitle]`, `[end]` and `[caption]`. Your wording comes first in the lists after the next scan. The file stays on your computer: Git ignores it.

Keep captions short, as long ones are shrunk to fit. Emoji don't show up properly.

## The plan, line by line

    video name | start | seconds | effect | caption

- **Video name** is the path inside `folder`.
- **Start** can be `95`, `1:35` or `1:02:03`.
- **Seconds** is how long the moment lasts in the finished clip.
- **Effect** is optional: `slow`, `fast`, `zoom`, `replay` or `none`. You can also give a speed from 0.25 to 8, such as `1.5`, and join them: `1.5 zoom`. A 4 second moment at `fast` uses 8 seconds of the video.
- **Caption** is optional: words shown at the top left while that moment plays. Leave the effect empty if you only want a caption: `video.mp4 | 1:35 | 4 | | Nice line`.

Lines that start with `#` are ignored. If `folder` or `music` isn't a full path, it is taken from where the plan is.

## Good clips

- 3 to 5 seconds suits most moments. Give a big moment, such as a rollover, 6 to 10.
- Start a second or two before the action.
- Use `--draft` until the cuts are right. It is much faster.
- Before you share a clip, look for faces, house numbers and number plates.

## Scan options

| Option | What it does |
|---|---|
| `--only NAME NAME` | only videos with one of these in the name |
| `--focus "rc cars"` | star the moments that show this |
| `--music FOLDER` | a folder of your own music to list on the page |
| `--every 3` | seconds between pictures (normally 6) |
| `--suggest 40` | how many moments to star (normally 20) |
| `--out FOLDER` | where the page goes (normally `work`) |
| `--jobs 2` | pictures taken at once (normally 4); lower it if the computer slows down |

## If something goes wrong

| Message or problem | What to do |
|---|---|
| `ffmpeg was not found` | Install FFmpeg, then open a new terminal. |
| `Music not found` | Check the path. On the page, choose your song from the list if you can. |
| `The focus option needs one more set-up step` | Run `.venv/bin/pip install -r requirements-focus.txt`. |
| `Nothing that looks like … was found` | Try simpler words, or leave `focus` empty. |
| `Pillow is missing` | Run the set-up lines in the README, and start the script with the Python in `.venv`. |
| `runs past the end` | The moment is longer than what is left of the video. Start earlier or make it shorter. |
| `Video not found` | Check `folder`. If it is on a network drive, check the drive is connected. |
| Scanning is slow | Copy the videos to your computer first, use `--only`, or raise `--every`. Videos with few keyframes take longer. |
| Building is slow | A full-quality clip can take several minutes. Check it with `--draft` first. |
