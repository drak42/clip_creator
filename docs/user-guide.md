# User guide

Start with the [README](../README.md) for setting up and making your first clip. This page covers the details.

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

![The wording and music part of the picking page](media/wording-music.png)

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

    video name | start | seconds | speed | caption

- **Video name** is the path inside `folder`.
- **Start** can be `95`, `1:35` or `1:02:03`.
- **Seconds** is how long the moment lasts in the finished clip.
- **Speed** is optional: `slow` (half), `fast` (double), or a number from 0.25 to 8. A 4 second moment at `fast` uses 8 seconds of the video.
- **Caption** is optional: words shown at the top left while that moment plays. Leave the speed empty if you only want a caption: `video.mp4 | 1:35 | 4 | | Nice line`.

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
| `Pillow is missing` | Run the set-up lines in the README, and start the script with the Python in `.venv`. |
| `runs past the end` | The moment is longer than what is left of the video. Start earlier or make it shorter. |
| `Video not found` | Check `folder`. If it is on a network drive, check the drive is connected. |
| Scanning is slow | Copy the videos to your computer first, use `--only`, or raise `--every`. Videos with few keyframes take longer. |
| Building is slow | A full-quality clip can take several minutes. Check it with `--draft` first. |
