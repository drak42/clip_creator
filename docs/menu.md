# The menu

The menu asks what you want, then runs `clip.py` with the right switches, so you don't have to remember them. Prefer buttons? Choose **7** for [the app](app.md).

## Start it

| System | How |
|---|---|
| **macOS** | double-click `menu.command`, or run `./menu.command` in a terminal |
| **Windows** | double-click `menu.bat` |
| **Linux** | run `./menu.command` in a terminal |

You need Python 3.10 or newer, and FFmpeg (see the [README](../README.md)). The menu can do the rest of the set-up for you.

![The menu](media/menu.png)

Type a number and press Enter.

![Setting up a watch folder with the menu](media/menu-watch.png)

## Answering its questions

- **Press Enter** to accept the answer in brackets. It remembers the folders you used last.
- **Folders and files:** type the path, or drag it from Finder or File Explorer into the window.
- **Type `-`** to clear some words that are already set, such as a title.
- **Press Ctrl+C** to go back to the menu.

## Choose the moments yourself

1. Choose **1**. Say which folder your videos and photos are in, and what to star if you like. The page opens in your browser.
2. Click the moments and photos you want, or star them first to make a shortlist. Then set the words, places, music, effects and shape, and press **Save plan**. The buttons that build the clip on the page itself only appear when [the app](app.md) opens it.
3. Back in the menu, choose **2**. Your newest plan is first in the list.
4. Make a quick draft, watch it, then say yes to build the real one.

## Have clips made for you

1. Choose **3** and give it a folder. Any folder will do, and a new one is made if it isn't there.
2. Answer the questions about what to look for and avoid, length, photos, words, date and place, music, look, effects and shape. They are saved in `clip.txt` in that folder. To change them later, choose **4**.
3. Choose **Keep watching** and copy videos in, or make a clip from what is already there. For that, you can check the moments and words on a page first, then choose **2** to build it.

Clips appear in the `clips` folder inside it. Press Ctrl+C to stop watching.

## What it runs

Before each job the menu shows the command it is running, such as:

    Running: clip.py watch /path/to/ClipDrop --once

You can type the same thing yourself. The [user guide](user-guide.md) explains every switch.

The one switch that isn't in the menu is `--wait`, for the watch folder. The menu uses the normal 30 seconds.

## Tests

    .venv/bin/python tests/test_menu.py
