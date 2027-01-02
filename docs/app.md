# The app

The app is `clip_creator` in a window. It does the same jobs as [the menu](menu.md), with buttons and boxes instead of questions.

The pictures here are from Windows. It looks a little different on macOS and Linux.

## Start it

| System | How |
|---|---|
| **macOS** | double-click `app.command`. A terminal window opens too: leave it open while you use the app |
| **Windows** | double-click `app.bat` |
| **Linux** | run `./app.command` in a terminal |

You need Python 3.10 or newer, and FFmpeg (see the [README](../README.md)). Some Pythons come without Tk, which the app uses. If so, it tells you what to install.

**The first time, press Set up.** It installs the other parts, including the one that finds particular things such as RC cars. The app also offers this when a job needs it.

## Choose the moments yourself

**On the first tab, 1. Pick moments:**

![The first tab](media/app-pick.png)

1. Choose the folder your videos and photos are in. Untick **Show photos as well** to leave photos out.
2. If you like, say which videos to use, what to star, such as `rc cars`, and what to avoid, such as `walking behind a person`. **Stay with action** is how long a starred moment can carry on while the action does. 0 keeps them all at 4 seconds.
3. Press **Look through the videos**. A page opens in your browser.
4. Click the moments and photos you want. Click a star to add something to your shortlist, or take it off. Then set the words, places, music, effects and shape. Press ▶ on a picture to [play it](user-guide.md#play-a-moment) first. Under each moment you can change when it starts, steady a shaky picture, choose the [change to the next one](user-guide.md#effects), and add a [picture in picture](user-guide.md#picture-in-picture). With a long list, press **All together** to [change every moment at once](user-guide.md#change-them-all-at-once).
5. Press **Quick draft** on the page to check it, then **Build the clip**. Leave the app open while it works. Each one opens when it is ready, and is saved in Downloads, or where the second tab says.
6. To share it, press **Put it on YouTube** or **Put it on Instagram**. See [sharing](#share-a-clip).

![Playing a moment](media/play.png)

**Or build it later.** Press **Save plan** on the page, then use the second tab, **2. Build a clip**:

![The second tab](media/app-build.png)

1. Your newest plan is at the top of the list. If you saved it somewhere other than Downloads, press **Choose another plan**.
2. Press **Quick draft** to check it, then **Build the clip**. Each one opens when it is ready.

## Share a clip

**Put it on YouTube** and **Put it on Instagram** are on the page once a clip is built, and on the second tab. They:

1. open the website in your browser
2. show the finished clip in its folder, ready to drag onto the website
3. copy the clip's title, so you can paste it

You sign in and press the last button yourself, so nothing is posted without you. The app never sees your password.

An [upright clip](user-guide.md#upright-clips) of up to 3 minutes goes on YouTube as a Short.

## Have clips made for you

**On the Watch folder tab:**

![The watch folder tab](media/app-watch.png)

1. Choose a folder, or type the name of a new one.
2. Set what you want: what clips are about, what to avoid, length, how long to stay with the action, words, date and place, music, look, effects, photos and shape.
3. Leave **Let me check the moments** ticked to see what was chosen before a clip is built. A page opens with the moments and words already filled in. Change what you like, then build it from the page. Untick it to have the clip built straight away.
4. Press one of these:

| Button | What it does |
|---|---|
| **Start watching** | makes a clip whenever you copy videos and photos in, until you press **Stop** |
| **Make a clip now** | uses the new videos already there, then stops. You can check the moments first |
| **Do them all again** | the same, including videos and photos already used. Good for trying other settings |
| **Save settings** | only saves. The other three save as well |
| **Open clips** | shows the finished clips |

The settings are kept in `clip.txt` in that folder, so each watch folder has its own.

## Good to know

- **Progress** is shown at the bottom. If something doesn't work, the reason is there too, with what to do about it.
- **Small problems are fixed for you.** If a moment runs past the end of its video, or a file is missing or damaged, the clip is still built. Lines that start with `Fixed:` say what changed, and the page lists them when the clip is ready.
- **An NVIDIA graphics card** is used by itself if you have one. It makes building much quicker. Above the bar, it says whether the graphics card or the processor is being used.
- **The page is only for this computer.** Its address starts with `127.0.0.1`, which other computers can't reach. If you close the app, the page stops working: open the app again and press **Open the page again**.
- **One job runs at a time.** Press **Stop** to end it.
- **The bar shows how far it is,** with a rough guess of the time left above it. Watching a folder shows this only while it is working on something.
- **Folders inside a watch folder** are looked in too.
- **Closing the app** stops what it is doing. It asks first.
- The [user guide](user-guide.md) explains every setting.
- **Buy me a coffee** opens [buymeacoffee.com/drak42](https://buymeacoffee.com/drak42). The app is free, so this is only if you want to.
- To change how long the watch folder waits for copying to finish, use `--wait` with the [watch command](user-guide.md#watch-make-clips-automatically).
