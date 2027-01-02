# clip_creator

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/drak42)

Turns a folder of long videos, and photos, into a short clip for YouTube, Shorts, Instagram Reels or WhatsApp, with titles, music and effects. It can also show when and where they were taken.
Your originals are only read, never changed.

![A short clip made with it](docs/media/demo.gif)

## Three ways to use it

First install FFmpeg (see [Set up](#set-up)). Then pick whichever suits you. They all do the same jobs.

| | macOS | Windows | Linux |
|---|---|---|---|
| **App**, with buttons and boxes | double-click `app.command` | double-click `app.bat` | run `./app.command` |
| **Menu**, answering questions in a terminal | double-click `menu.command` | double-click `menu.bat` | run `./menu.command` |
| **Commands**, typed yourself | see below | see below | see below |

The app and the menu can do the rest of the set-up for you. The app is the easiest: you pick moments and build the clip on one page, and it helps you put it on YouTube or Instagram.

![The app](docs/media/app-watch.png)

![The menu](docs/media/menu.png)

Guides: [the app](docs/app.md), [the menu](docs/menu.md), [commands and settings](docs/user-guide.md).

## Set up

Download the [latest release](https://github.com/drak42/clip_creator/releases/latest): choose **Source code (zip)** and unpack it. [What changed](CHANGELOG.md) lists each version.

You need Python 3.10 or newer, and FFmpeg.

| | Get FFmpeg | Set up, from this folder |
|---|---|---|
| **Linux** (Debian, Ubuntu) | `sudo apt install ffmpeg python3-venv` | `python3 -m venv .venv` then `.venv/bin/pip install -r requirements.txt` |
| **Windows** | `winget install Gyan.FFmpeg`, then open a new terminal | `py -m venv .venv` then `.venv\Scripts\pip install -r requirements.txt` |
| **macOS** | `brew install ffmpeg`, or install [Shotcut](https://shotcut.org), which includes it | `python3 -m venv .venv` then `.venv/bin/pip install -r requirements.txt` |

The commands below are for Linux and macOS. On Windows, use `.venv\Scripts\python` in place of `.venv/bin/python`.

## Make a clip

**1. Look through the videos**

    .venv/bin/python clip.py scan "/path/to/GoPro Footage"

On Windows, a folder looks like `"D:\GoPro Footage"`.

This takes a picture every 6 seconds and builds a page, `work/pick.html`. Add `--only GP06 GP05` to look at just some videos, or `--every 3` for more pictures. A new scan replaces the page from the last one; use `--out` to keep both.

**2. Pick the moments**

Open the page and click the pictures you like. Set the order, how long each one lasts, the wording, music and effects, then press **Save plan**. You can also type where each video was taken, choose a wide or upright clip, steady a shaky picture, and show a second camera as a [picture in picture](docs/user-guide.md#picture-in-picture). Any moment can have [its own transition](docs/user-guide.md#effects) to the next one. You can listen to the music before you choose it.

![A second camera fading in, growing to fill the screen, and changing places](docs/media/pip-ways.jpg)

If the app opened the page, press ▶ on a picture to play that moment, and set exactly where it starts and ends:

![Playing a moment before choosing it](docs/media/play.png)

For the titles, choose ready-made wording or type your own. Each moment can also have its own caption, such as "Rollover!".

![The page for picking moments](docs/media/pick.png)

A ★ marks frames that are bright, sharp and changing, or the best matches if you gave a focus. Starred moments stay with the action until it breaks, for up to 15 seconds.

**3. Build it**

If you opened the page from the app, press **Quick draft** or **Build the clip** on the page. Otherwise:

    .venv/bin/python clip.py make ~/Downloads/plan.txt --draft
    .venv/bin/python clip.py make ~/Downloads/plan.txt

The first line makes a quick, small version to check the cuts. The second makes the real one. The clip is saved next to the plan, or in the folder you give with `--out`. It never overwrites an earlier clip.

An NVIDIA graphics card is used if you have one, which makes building much quicker. Small problems, such as a moment that runs past the end of its video, are put right for you, and you are told what changed. If it can't go on, it says what to do.

## Or let it make clips by itself

Choose any folder to be your watch folder, and type it after `watch`. Videos you put in it, or in folders inside it, are turned into clips, with a few photos mixed in if there are any:

    .venv/bin/pip install -r requirements-focus.txt
    .venv/bin/python clip.py watch ~/Movies/ClipDrop --focus "rc cars"

The first line is only needed once, and only if you want to use a focus. The second starts watching `ClipDrop` in your Movies folder. It makes the folder if it isn't there, and a file in it called `clip.txt`. Open that to say what you want: the focus, length, titles, music and so on. Finished clips go in `clips`, inside the folder. Your videos stay where you put them.

**Focus** is what the clip should be about, in plain words: `rc cars`, `horses`, `person, dog`. The first time you use it, it downloads a picture-recognition model: 36 MB for everyday things such as people, horses and dogs, or about 600 MB for anything else, such as `rc cars`. It runs on your own computer, so your videos are never sent anywhere. It gets things wrong sometimes, so watch each clip before you share it.

`scan` can use a focus too: add `--focus "horses"` to star the best matches on the page.

**Avoid** is the opposite: `--avoid "walking behind a person"` when you scan, or `avoid:` in `clip.txt`, leaves those parts out.

## The plan

The plan is plain text, so you can change it by hand:

    folder: /path/to/GoPro Footage
    title: RC crawling day
    subtitle: Bush tracks and river rocks
    end: Thanks for watching
    music: auto
    sound: 0
    look: film
    transition: fade
    for: youtube whatsapp

    GOPR3885.MP4 | 4:38 | 8 | | Rollover!
    GP063885.MP4 | 5:39 | 5 | slow
    summit.jpg | 0:00 | 3

Each moment is: video, start time, seconds in the finished clip, then an effect (`slow`, `fast`, `zoom`, `replay`, or a speed such as `1.5`) and a caption if you want them. For a caption without an effect, leave the effect empty, as in the first line. A photo's start time is always `0:00`, and its effect can be `zoom` or `none`. Add `steady` to the effect to take out camera shake. In an upright clip, add `left`, `middle`, `right` or `whole` to the effect to say which part of a wide picture to keep.

| Setting | What it does |
|---|---|
| `music` | `auto` (upbeat), `calm` or `driving` for a tune made by the script, `none`, or the path to a music file. Put `\|` between several to play them one after another, or give a folder |
| `music start` | where in your music file to start, such as `0:45` |
| `sound` | how loud the camera's own sound is, 0 to 100. It starts at 0 because cameras pick up people talking |
| `look` | `vivid`, `plain`, `film`, `warm`, `cool`, `vintage` or `black and white` |
| `date`, `place` | `auto` shows when and where the videos were filmed at the start, if they say. Or type your own |
| `place on moments` | `on` shows the nearest town in the top right corner of each moment, if the video or photo says, or you typed it |
| `transition` | how one moment changes to the next: `cut`, `fade`, `black`, `white`, `wipe`, `slide`, `circle` or `mix`, and [15 more](docs/user-guide.md#effects) |
| `effect` | for every moment without its own: `none`, `zoom`, `slow`, `fast` or `slow zoom` |
| `where` | types a place for a file or folder, such as `where: Sunday crawl \| Woodhill Forest` |
| `shape` | `wide`, or `upright` for YouTube Shorts and Instagram Reels |
| `upright fit` | in an upright clip, `fill` the screen or show the `whole` picture over a blurred copy |
| `photo zoom` | `on` moves in slowly on photos, `off` keeps them still |
| `for` | `youtube` (1080p), `whatsapp` (720p, aims for under 16 MB), or both |

To see your own songs in the list on the page, put them in a folder called `music` next to `clip.py`, or add `--music /path/to/folder` when you scan.

The built-in tunes are generated by the script. If you use your own file, check you're allowed to use that music on YouTube.

Whole seconds land on the beat of the built-in tunes, so cuts look best with whole numbers.

The [user guide](docs/user-guide.md) has step-by-step instructions and explains every command, switch and setting, with examples. It also covers watch folders, effects, sound and music, wording, places, upright clips, and what to do when something goes wrong.

## Tests

    .venv/bin/python tests/test_clip.py
    .venv/bin/python tests/test_menu.py
    .venv/bin/python tests/test_app.py
    .venv/bin/python tests/test_serve.py

The same tests run on Linux, Windows and macOS each time changes are pushed.

## Support

clip_creator is free and open source. If you like it, you can [buy me a coffee](https://buymeacoffee.com/drak42) ☕. Bug reports and ideas are just as welcome: [open an issue](https://github.com/drak42/clip_creator/issues).

## Thanks

Town names are from [GeoNames](https://www.geonames.org), used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with parts of towns and unused details left out.

## Licence

[MIT](LICENSE). You can use, change and share this, as long as you keep the copyright notice.
