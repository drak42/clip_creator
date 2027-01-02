# User guide

**Don't want to type commands?** Use [the app](app.md), which has buttons and boxes, or [the menu](menu.md), which asks questions in a terminal.

This guide explains every command, switch and setting. Start with the [README](../README.md) for setting up.

- [The app](app.md) and [the menu](menu.md): the easy ways
- [How to use it](#how-to-use-it): start here to type the commands yourself
- [The three commands](#the-three-commands)
- [scan](#scan-find-the-moments), [make](#make-build-a-clip), [watch](#watch-make-clips-automatically)
- [All the settings](#all-the-settings)
- [Common jobs](#common-jobs)
- More about: [the watch folder](#watch-folder), [effects](#effects), [sound and music](#sound-and-music), [photos](#photos), [wording](#wording), [date and place](#date-and-place), [upright clips](#upright-clips), [plans](#the-plan-line-by-line)
- [If something goes wrong](#if-something-goes-wrong)

## How to use it

First do the set-up in the [README](../README.md). You only do that once. Then open a terminal and go to the `clip_creator` folder:

    cd /path/to/clip_creator

There are two ways to make a clip. On Windows, type `.venv\Scripts\python` wherever you see `.venv/bin/python`.

### Way 1: choose the moments yourself

1. **Scan your videos.** Put the folder your videos are in where this says `/path/to/videos`:

       .venv/bin/python clip.py scan "/path/to/videos"

2. **Open the page it made,** `work/pick.html`, in your browser.
3. **Click the pictures you want.** You can [star them first](#stars) to make a shortlist. On the right, set the order, length, words, places, music, effects and shape.
4. **Press Save plan.** Your browser saves `plan.txt`, usually in Downloads.
5. **Check it with a quick draft,** then build the real one:

       .venv/bin/python clip.py make ~/Downloads/plan.txt --draft
       .venv/bin/python clip.py make ~/Downloads/plan.txt

6. **Find your clip** next to the plan. This one is `plan-youtube.mp4`.

### Way 2: let it choose, with a watch folder

The watch folder is **any folder you choose**. There is no switch for it and none is set up for you: it is the folder you type after `watch`. If it doesn't exist, it is made for you.

1. **Start watching.** This uses a folder called `ClipDrop` in Movies:

       .venv/bin/python clip.py watch ~/Movies/ClipDrop --focus "rc cars"

   To use `--focus`, first run `.venv/bin/pip install -r requirements-focus.txt` once. Or leave `--focus` out to get the liveliest moments.

2. **Open `clip.txt`** in that folder and say what you want: length, titles, music, effects. Save it.
3. **Copy videos into the folder,** and photos if you have some. Wait for the terminal to say `Finished`.
4. **Find your clip** in the `clips` folder inside the watch folder.
5. **Press Ctrl+C** in the terminal to stop.

Type the same folder next time to carry on with it. For a second watch folder with different settings, type a different folder. Each has its own `clip.txt`.

## The three commands

| Command | Use it to |
|---|---|
| `scan` | look through your videos and make a page where you pick moments |
| `make` | build a clip from the plan that page saves |
| `watch` | have clips made for you from any videos put in a folder |

For a clip you choose yourself, use `scan`, then `make`. To leave it all to the script, use `watch`.

Run them from the `clip_creator` folder. They all start the same way:

| Linux and macOS | Windows |
|---|---|
| `.venv/bin/python clip.py ...` | `.venv\Scripts\python clip.py ...` |

The examples below show the Linux and macOS form.

- **Switches** start with `--` and change what a command does. Leave them all out to get the usual behaviour.
- **Put quotes** around anything with a space in it, such as `"GoPro Footage"` or `"rc cars"`.
- **Put the folder or plan first**, then the switches.
- **For a reminder**, add `--help`, as in `clip.py scan --help`.

## scan: find the moments

    .venv/bin/python clip.py scan FOLDER [switches]

It looks in the folder, and any folders inside it, then makes `pick.html`. Open that page in your browser.

| Switch | Usually | What it does |
|---|---|---|
| `--focus "rc cars"` | off | stars the moments that best match these words, instead of the liveliest ones. Separate different things with commas. See [Focus](#focus) |
| `--avoid "walking behind a person"` | off | never stars moments that show this. See [Avoid](#avoid) |
| `--longest 30` | 15 | stays with the action in a starred moment for up to this many seconds. 0 keeps them all at 4. See [Staying with the action](#staying-with-the-action) |
| `--only NAME NAME` | all videos | uses only videos with one of these in the file name. `--only 3885 3886` finds `GOPR3885.MP4` and `GP013886.MP4` |
| `--photos no` | `yes` | leaves photos off the page |
| `--every 3` | 6 | seconds between pictures. Lower finds shorter moments but takes longer. The lowest is 0.5 |
| `--suggest 40` | 20 | how many moments to star to begin with. 0 means none |
| `--music FOLDER` | the `music` folder next to `clip.py` | lists the songs in this folder on the page as well |
| `--out FOLDER` | `work` | where to put the page and its pictures. Use a different one to keep an earlier page |
| `--jobs 2` | 4 | how many pictures to take at once. Lower it if the computer slows down |

## make: build a clip

    .venv/bin/python clip.py make PLAN [switches]

The plan is the file the page saves, usually `plan.txt` in your Downloads folder.

| Switch | Usually | What it does |
|---|---|---|
| `--draft` | off | makes a small, rough version quickly so you can check it. It ignores `for`, and its name ends in `-draft`, or `-draft-upright` for an upright clip |
| `--out FOLDER` | next to the plan | where to save the clip |
| `--processor` | off | builds without the graphics card. An NVIDIA card is used if there is one, as it is much quicker |

Clips are named after the plan: `plan.txt` makes `plan-youtube.mp4`. If that name is taken, the next is `plan-youtube-2.mp4`. Nothing is overwritten.

## watch: make clips automatically

    .venv/bin/python clip.py watch FOLDER [switches]

`FOLDER` is your watch folder. It can be any folder, and is made if it doesn't exist. The command keeps running until you press Ctrl+C. What it makes is set in `clip.txt`, inside the folder. See [Watch folder](#watch-folder).

| Switch | Usually | What it does |
|---|---|---|
| `--focus "horses"` | none | what clips should be about. This is only used when `clip.txt` is first made. After that, change `focus` in `clip.txt` |
| `--once` | off | makes clips from what is there now, then stops. It doesn't wait, so make sure copying has finished |
| `--redo` | off | makes clips again from every video in the folder, including ones already used |
| `--check` | off | chooses the moments, then makes a page to check and change them on, instead of building the clip. See [check first](#check-before-building) |
| `--page FOLDER` | `work` | where `--check` puts the page |
| `--wait 60` | 30 | seconds a video must stay unchanged before it is used. Raise it if copying often pauses |

## All the settings

These go in a plan or in a watch folder's `clip.txt`, one to a line, such as `look: film`. Leave out any you don't need.

| Setting | Choices | If left out |
|---|---|---|
| `title` | any words | no title |
| `subtitle` | any words. Needs a title | none |
| `end` | any words | no end title |
| `date` | `none`, `auto` for the date in the videos, or your own words | `none` |
| `place` | `none`, `auto` for the nearest town to where they were filmed, or your own words | `none` |
| `place on moments` | `on` to show the nearest town in the top right corner of each moment, or `off` | `off` |
| `music` | `auto`, `calm`, `driving`, `none`, or the path to a file or folder. Put `\|` between several. See [several songs](#several-songs) | `auto` |
| `music start` | a time, such as `0:45`. For your own music only | the beginning |
| `sound` | camera sound, 0 to 100 | 0 |
| `look` | `vivid`, `plain`, `film`, `warm`, `cool`, `vintage`, `black and white` | `vivid` |
| `transition` | `cut`, `fade`, `black`, `white`, `wipe`, `slide`, `circle`, `mix`, `zoom`, `blur`, `cover`, `reveal`, `clock`, `dissolve`, `pixels`, `doors`, `diagonal`, `wipe right`, `wipe up`, `wipe down`, `slide right`, `slide up`, `slide down`. See [effects](#effects) | `cut` |
| `effect` | `none`, `zoom`, `slow`, `fast`, `slow zoom` | `none` |
| `photo zoom` | `on` to move in slowly on photos, or `off` | `on` |
| `shape` | `wide`, or `upright` for Shorts and Reels | `wide` |
| `upright fit` | in an upright clip, `fill` the screen, or show the `whole` picture over a blurred copy | `fill` |
| `for` | `youtube`, `whatsapp`, or both | `youtube` |

To type a place for a file or folder, add as many `where:` lines as you need. See [date and place](#date-and-place).

Only in a plan:

| Setting | Choices | If left out |
|---|---|---|
| `folder` | where the videos are | the folder the plan is in |

Only in `clip.txt`:

| Setting | Choices | If left out |
|---|---|---|
| `focus` | what to look for, such as `rc cars` or `person, dog` | the liveliest moments |
| `avoid` | what to leave out, such as `walking behind a person` | nothing |
| `length` | seconds, up to 1800 | 60 |
| `moment` | seconds for each moment, at least 1 | 4 |
| `longest moment` | how long a moment can stay with the action, up to 120 seconds, or `off` | 15 |
| `clips` | `one` from all the videos added together, or `each` | `one` |
| `photos` | `none`, `some` for a few between the video moments, or `all` for as many as fit | `some` |
| `photo time` | seconds to show each photo, 1 to 60 | 3 |

## Common jobs

**Pick moments from one day's videos, with RC cars starred**

    .venv/bin/python clip.py scan "/path/to/GoPro Footage" --only 3885 --focus "rc cars"

**Look more closely for short moments**

    .venv/bin/python clip.py scan "/path/to/GoPro Footage" --every 2 --suggest 40

**Check a clip, then make the real one**

    .venv/bin/python clip.py make ~/Downloads/plan.txt --draft
    .venv/bin/python clip.py make ~/Downloads/plan.txt --out ~/Movies

**Make a WhatsApp version of the same clip:** change `for` in the plan to `whatsapp`, and run `make` again.

**Turn a folder of videos into a clip now, without leaving anything running**

    .venv/bin/python clip.py watch ~/Movies/ClipDrop --once

**Try different settings on the same videos:** change `clip.txt`, then:

    .venv/bin/python clip.py watch ~/Movies/ClipDrop --once --redo

## Watch folder

    .venv/bin/python clip.py watch ~/Movies/ClipDrop

Leave it running and copy videos in, and photos if you like. It waits until a video has stopped changing for 30 seconds, so it won't start on a half-copied one. Press Ctrl+C to stop it. It only works while it is running.

It looks in folders inside the watch folder too, such as the one a Synology File Request makes for each person who sends you videos. It passes over:

- the `clips` folder
- hidden folders, and a NAS's own, such as `@eaDir` and `#recycle`
- any folder with its own `clip.txt`, as that is a separate watch folder

If videos come from different people, set `clips: each` to get a clip for each video. With `clips: one`, videos that arrive together share a clip.

What it makes is set by `clip.txt` in the folder, which is made for you with notes on each setting. [All the settings](#all-the-settings) lists them. You can change it at any time.

A clip is shorter than `length` if there aren't enough good moments.

Inside the folder's `clips` folder you'll find:

- the finished clips
- a plan for each clip, so you can change the moments or add captions and build it again with `clip.py make`
- `log.txt`, which says what was made, and why if something wasn't

Each video is used once. To use them all again, add `--redo`. If a video couldn't be used, it is tried again when you change the video or `clip.txt`.

Add `--once` to deal with what is there now and then stop.

Exact copies of a video or photo are left out, such as one posted in two chats. With `clips: each`, copies still get a clip each.

### Check before building

A long clip can take an hour to build, so it helps to check it first:

    .venv/bin/python clip.py watch ~/Movies/ClipDrop --check

This chooses the moments and makes a page with them already in your clip, along with the words, music and effects from `clip.txt`. Take off any you don't want, add others, fix the words, then press **Save plan** and [build it](#make-build-a-clip) as usual.

- Like `--once`, it uses what is there now, then stops. Add `--redo` to use everything again.
- It needs `clips: one`.
- What you change on the page goes in the plan. It doesn't change `clip.txt`.

### Focus

- Use plain words for things you can see: `rc cars`, `horses`, `a red tractor`. Put a comma between different things; any of them counts.
- It is most reliable with everyday things: people, horses, dogs, cats, birds, cows, sheep, cars, trucks, bikes, boats and about 70 others. It can use any other words too, but is wrong more often.
- It finds things best when they are clear and not too small in the picture.
- If nothing matches, no clip is made. If the matches are weak, a clip is made and `log.txt` says it isn't sure.
- It recognises kinds of things, such as a person. It doesn't know who anyone is.
- Allow a few minutes for each batch. Long videos are looked at every 1 to 10 seconds, so a very short moment can be missed.

### Avoid

`avoid` is the opposite of `focus`. It leaves out things you don't want to see:

    avoid: walking behind a person, legs and feet

- On the page, pictures to avoid are dimmed and not starred. You can still add one by clicking it.
- It wins over `focus`. A picture that shows an RC car and something to avoid is left out.
- Say what the picture looks like, such as `walking behind a person` or `a blurry photo`. It judges still pictures, so it can't tell what is happening between them.
- Be careful with everyday words. `person` leaves out every picture with anyone in it, even far away.
- It gets things wrong sometimes, so check the clip. To cut a bit off a moment yourself, change its [start and length](#start-and-length).
- It needs the same extra part as `focus`.

### Staying with the action

Most moments are 4 seconds. When the action goes on for longer, the app stays with it until it breaks, then moves on to the next moment. It breaks when:

- the movement stops for two seconds
- what you asked for with `focus` goes out of the picture
- something you asked to `avoid` comes into it
- it reaches the longest time allowed, usually 15 seconds

Change the limit with `longest moment` in `clip.txt`, or `--longest` when you scan. `longest moment: off` or `--longest 0` keeps every moment the same length. On the page, a picture says how long its action is, as in `1:35 · lasts 12 s`. Moments you pick that weren't starred start at 4 seconds.

It goes by how much the picture changes, so it works best with a camera that is on something moving, such as a car. If the camera is still and the action is small, moments stay short.

## Choosing on the page

![The choices on the picking page](media/choices.png)

Everything below can be chosen here, or written in a plan. For a watch folder, put it in `clip.txt`.

### Stars

Stars are your shortlist. The page starts with some on the pictures that look best, and you can change them:

- **Star or unstar one:** click the star in its corner. Or move to a picture with Tab and press S.
- **See only your shortlist:** tick **Show only starred**.
- **Use them all:** press **Add all starred to the clip**. Clicking a picture still adds just that one.
- **Start again:** press **Unstar all**. If you didn't mean to, press **Put the stars back**.

Your stars are still there if you close the page and open it again in the same browser. A new scan starts afresh.

### Play a moment

When the app opened the page, press ▶ on a picture, or move to it with Tab and press P. It plays the moment, with five seconds before and after it to look around in.

![Playing a moment](media/play.png)

- **Start here** and **End here** set the start and end to what is showing now.
- **Add to the clip** adds it. **Play the moment** plays it again.

The first time, it takes a moment to make a small copy, because browsers can't play what every camera records. Your clip is still made from the original. Effects, looks and steadying don't show here: use **Quick draft** for those.

### Order

Videos are shown in the order they were filmed, and **Add all starred to the clip** keeps that order. Moments you click go in the order you click them. Use the arrows to move one, or press **Put in the order filmed** to sort them all. Photos are still [mixed in](#photos), unless you choose to place them yourself.

The time comes from the file. If it has none, as with WhatsApp, the date and time in its name are used. Files with neither come last. If you use several cameras, check their clocks agree.

### Start and length

Each moment in your clip has two boxes:

- **Start at** is when it starts in the video, such as `1:35` or `95.5`. Use a later time to cut off a bit you don't want.
- The number beside its name is how many seconds it lasts.

If a later start leaves too little video, the moment is made shorter.

### Change them all at once

Once your clip has two or more moments, there is a switch above the list:

- **Each on its own** shows the effect, caption, place and start under every moment.
- **All together** shrinks the list to one line for each moment, and shows one set of controls for all of them: seconds, effect, steadying and, in an upright clip, which part to keep. Videos and photos have their own seconds.

![Changing every moment at once](media/together.png)

Captions, places and start times are kept, though a start moves earlier if a longer moment wouldn't fit. **Put them back as they were** undoes what you changed, until you press **Each on its own**. You can set most of them together first, then switch back to change a few.

## Looking again is quicker

The first look at a folder takes the longest. What it finds is remembered, so looking again with other settings, a new title or a few more videos only has to deal with what is new. The first `focus` or `avoid` means looking at every picture, which can take minutes. After that, trying other words takes seconds, unless they are a different kind: everyday things and other words are looked for separately.

This is kept on your computer in `remembered`, inside the `clip_creator` folder. It holds small pictures from your videos and photos, and goes no higher than about 2 GB: what you used longest ago is dropped first. You can delete it at any time to free the space or remove the pictures, and the next look will just take longer.

## Photos

Photos can go in a clip along with the videos. Each is shown for 3 seconds, with a slow zoom in. Upright photos are shown whole, over a blurred copy of themselves, so nothing is cut off.

![An upright photo in a clip](media/photo.jpg)

**On the page,** photos are at the bottom: press **Go to photos**. Click the ones you want, then set how long each is shown, and a caption if you like. Under **Photos** on the right, choose the slow zoom or keep them still.

**Photos are mixed in at random** between the video moments, which stay in order. They are spread through the whole clip, and the list shows where each one went. Under **Where photos go**:

- Press **Mix again** for a different mix.
- To place them yourself, use the arrows in the list. The page then keeps your order, and anything you add goes at the end.

**In a watch folder,** `clip.txt` says what to do with them:

| Setting | What it does |
|---|---|
| `photos: some` | mixes a few in at random between the video moments, about a quarter of the clip. If there aren't many good moments, it can use more. Photos wait until there are videos to go with |
| `photos: all` | uses as many as fit in `length`, then fills the rest with video. This also makes a clip from photos alone |
| `photos: none` | leaves them out |

- Photos need `clips: one`. With `clips: each` they are left out.
- With a `focus`, `some` only uses photos that match it. `all` uses any.
- JPG, PNG, WebP and iPhone HEIC photos work. Very small ones are left out.
- `slow`, `fast` and `replay` don't apply to photos.

## Upright clips

For YouTube Shorts and Instagram Reels, choose **Upright** under **Shape** on the page, or:

    shape: upright

![An upright clip](media/upright.jpg)

Wide videos and photos fill the screen, which loses about two thirds of the picture at the sides. If what matters isn't in the middle, choose the part to keep under that moment on the page. In a plan, put `left`, `middle`, `right` or `whole` with the moment's effect:

    GOPR0012.MP4 | 2:15 | 5 | left
    GOPR0012.MP4 | 3:40 | 5 | slow right

`whole` shows the whole picture over a blurred copy of itself. For every moment, use `upright fit: whole`.

Words are kept away from the top and bottom, where YouTube and Instagram put their own. The clip's name ends in `-upright`. YouTube shows upright videos of up to 3 minutes as Shorts.

## Upright videos

Videos that aren't widescreen, such as those from a phone held upright, are shown whole over a blurred, darker copy of themselves. This is the same as for photos, and happens by itself.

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
| `wipe right`, `wipe up`, `wipe down` | the same wipe, the other ways |
| `slide right`, `slide up`, `slide down` | the same slide, the other ways |
| `diagonal` | wipes across from a corner |
| `cover`, `reveal` | the new one slides over the top, or the old one slides off it |
| `zoom`, `blur` | zooms into the next one, or smears sideways like a fast turn |
| `clock`, `doors` | sweeps round like a clock hand, or opens from the middle to each side |
| `dissolve`, `pixels` | breaks up into specks, or into blocks |
| `mix` | fade, slide, circle and wipe in turn |

They last up to half a second and don't change the length of the clip.

![What the transitions look like half way](media/transitions.jpg)

**Between moments** sets the one used everywhere. To use another after one moment, choose it in the last box under that moment on the page. In a plan, put a `then:` line between the two:

    GOPR0012.MP4 | 2:15 | 5
    then: zoom
    GOPR0012.MP4 | 3:40 | 5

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

### Picture in picture

Show a second video in a corner of a moment. It is best with two cameras filming the same thing.

![Fade, grow and change places](media/pip-ways.jpg)

On the page, press **+ Picture in picture** under a moment and choose the second video. Then set:

- **which corner,** and how big: small, medium or large
- **what it does:**

| | What you see |
|---|---|
| `fade` (top row) | it fades in, and fades out at the end of the moment |
| `grow` (middle row) | half way through, it grows to fill the screen |
| `swap` (bottom row) | the same, then the first video comes back in the corner |

- **where it starts.** If both files say when they were filmed, they are lined up for you, and videos filmed at the same time are at the top of the list. Camera clocks often differ, so check it. Press **▶**, find the point that matches the start of the main one, and press **Start here**. Then use **−** and **+** to nudge it a tenth of a second at a time, and check with **Quick draft**.

![The choices for picture in picture](media/pip.png)

If you move the start of the moment, the second video moves with it. In a plan, put an `inset:` line under the moment: the second video, where it starts, then the corner, size and what it does:

    GOPR0012.MP4 | 2:15 | 5
    inset: bank camera.mp4 | 0:48.2 | top right small grow

Left out, those are `bottom right`, `medium` and `fade`.

- Only the main video's sound is used.
- Titles go at the bottom left, captions at the top left and places at the top right, so the bottom right is usually clear.
- A moment's effect, such as slow motion, is used on both. Steadying is only for the main one.
- It doesn't work with photos.
- If the second video ends too soon, it fades out early or is left off, and you are told.

### Steady a shaky picture

Tick **Steady a shaky picture** under a moment on the page, or add `steady` to its effect in a plan:

    GOPR0012.MP4 | 2:15 | 5 | steady
    GOPR0012.MP4 | 3:40 | 5 | slow steady

- It moves in a little, to hide the edges as the picture shifts.
- It takes longer to build, because the moment is looked through first.
- It can't fix blur. If the camera is fixed to a car, it may fight the car's own movement, so check with a draft.
- It is best with an FFmpeg that includes vid.stab, which the usual Windows and Linux ones do. Others use a simpler way.

## Sound and music

A clip can have music, the camera's own sound, both, or neither.

On the picking page, the **Music** list has:

- three tunes made by the script: Upbeat, Calm and Driving
- **your music**, if you have a folder called `music` next to `clip.py`, or used `--music /path/to/folder` when you scanned
- **Another file…**, to type the path to any music file
- **No music**

Press play to listen to the one you've chosen. This doesn't work for **Another file…**. For your own music you can also say where in the song to start.

### Several songs

A long clip can outlast a song. To play more, choose them one at a time under **Then play, for a long clip**, or choose **Add all your music**. Use the arrows to change the order.

- Each song plays to its end and fades into the next.
- If the clip outlasts them all, they start again from the first.
- If the clip ends first, the rest aren't used.
- `music start` is for the first song.

In a plan or `clip.txt`, put `|` between them, or give a folder to play everything in it in order of name:

    music: /path/to/first.mp3 | /path/to/second.mp3 | driving
    music: /path/to/My music

### Music in a plan

You can set the same things in the plan:

| You want | Put in the plan |
|---|---|
| A tune the script makes | `music: auto` (upbeat), `music: calm` or `music: driving` |
| Your own music | `music: /path/to/song.mp3` |
| Several songs, one after another | `music: one.mp3 \| two.mp3`, or a folder |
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

## Date and place

The intro can show when and where the videos and photos were taken, under the title:

![An example of the date and place on the intro](media/intro.jpg)

    title: River crawl
    date: auto
    place: auto

With `auto`, the details come from the videos and photos used in the clip. If they cover several days or towns, it shows them all, such as `30–31 December 2026`. If they don't have the details, type them instead, such as `place: Woodhill Forest`.

To show where each moment was taken while it plays, in the top right corner, add:

    place on moments: on

![A place in the top right corner](media/place.jpg)

It works with or without the intro. Videos and photos that don't say where they were taken show no place, unless you type one. The page tells you if any are missing.

**To type a place,** use the box under each moment on the page. It is for the whole file, so every moment from it gets the same place. To do a folder at once, use **Place for everything in**, and choose **the whole folder** or one inside it. The page remembers what you type for the next time you look at that folder.

In a plan or `clip.txt`, put one line for each file or folder:

    where: Sunday crawl | Woodhill Forest
    where: Bob/GOPR0012.MP4 | Muriwai

Use `.` for everything. A file's own place comes before its folder's, and what you type is used instead of the place found.

| Filmed with | Date | Place |
|---|---|---|
| iPhone | yes | yes, if Location is allowed for the Camera app |
| Android phone | yes | yes, if location tags are on in the Camera app |
| GoPro with GPS | yes | yes, if GPS was on and had found its position |
| GoPro without GPS, such as HERO4 and older | yes | no, so type it |
| Other cameras | usually | rarely |

**Details can get lost on the way.** WhatsApp and other messaging apps usually remove them. On an iPhone, the photo picker has an **Options** button where Location can be turned off or on before sending. Sending the original file keeps the most.

**Privacy.** Only the nearest town is shown, never the exact spot, and the exact spot isn't saved in the finished clip. It is looked up in a list on your own computer, so nothing is sent anywhere. Even a town can say more than somebody wants, so ask before showing where another person's video was filmed. They are all off until you turn them on.

**If the date is a day out,** the camera's clock may be wrong, or the video was filmed in another time zone and doesn't say where.

## The plan, line by line

    video name | start | seconds | effect | caption

- **Video name** is the path inside `folder`.
- **Start** can be `95`, `1:35` or `1:02:03`.
- **Seconds** is how long the moment lasts in the finished clip.
- **For a photo,** put `0:00` as the start, as in `summit.jpg | 0:00 | 3`. Its effect can be `zoom` or `none`.
- **Effect** is optional: `slow`, `fast`, `zoom`, `replay` or `none`. You can also give a speed from 0.25 to 8, such as `1.5`, and join them: `1.5 zoom`. Add `steady` to [steady a shaky picture](#steady-a-shaky-picture). In an [upright clip](#upright-clips), add `left`, `middle`, `right` or `whole`. A 4 second moment at `fast` uses 8 seconds of the video.
- **Caption** is optional: words shown at the top left while that moment plays. Leave the effect empty if you only want a caption: `video.mp4 | 1:35 | 4 | | Nice line`.

Under a moment, a `then:` line sets the [transition](#effects) after it, and an `inset:` line adds a [picture in picture](#picture-in-picture).

Lines that start with `#` are ignored. If `folder` or `music` isn't a full path, it is taken from where the plan is.

## Good clips

- 3 to 5 seconds suits most moments. Give a big moment, such as a rollover, 6 to 10, or let it [stay with the action](#staying-with-the-action).
- Start a second or two before the action.
- Use `--draft` until the cuts are right. It is much faster.
- While it works, a percentage shows how far it is, with a rough guess of the time left.
- Long clips are built a few moments at a time and then joined, so they don't need more memory than short ones. While building, they need free disk space of about twice the size of the finished clip.
- Before you share a clip, look for faces, house numbers and number plates.

## If something goes wrong

If you report a problem, say which version you have. It is in the app's title bar and at the top of the menu, or run `.venv/bin/python clip.py --version`.

Most messages have a **What to do** line that says how to put it right.

Small problems don't stop a clip from being built. Lines that start with `Fixed:` say what was changed, and the page lists them when the clip is ready:

- A moment that runs past the end of its video starts a little earlier, or is made shorter.
- A video or photo that is missing or damaged is left out, if there are others.
- A photo is shown without effects that only work on videos.

| Message or problem | What to do |
|---|---|
| `ffmpeg was not found` | Install FFmpeg, then open a new terminal. |
| `Music not found` | Check the path. On the page, choose your song from the list if you can. |
| `Focus and avoid need one more set-up step` | Run `.venv/bin/pip install -r requirements-focus.txt`. |
| `Nothing that looks like … was found` | Try simpler words, or leave `focus` empty. If it says some was left out, try narrower words for `avoid`. |
| `Pillow is missing` | Run the set-up lines in the README, and start the script with the Python in `.venv`. |
| `Video not found`, `Photo not found` | Check `folder`. If it is on a network drive, check the drive is connected. |
| Scanning is slow | Copy the videos to your computer first, use `--only`, or raise `--every`. Videos with few keyframes take longer. |
| `… is a HEIC photo, which needs one more part` | Run `.venv/bin/pip install -r requirements.txt` again, or press **Set up** in the app. |
| Photos aren't used in a watch folder | Check `log.txt` in `clips`. They need `clips: one`, and with `photos: some` they wait for videos. |
| No date or place is shown | The videos may not have them, as with GoPros without GPS. [Type your own](#date-and-place). Check that one of the two place settings is on. |
| Parts you don't want are still used | Add words to [`avoid`](#avoid) that describe the picture, or change the moment's [start and length](#start-and-length). |
| Moments are too long | Lower `longest moment`, or set it to `off`. |
| The page has no **Build the clip** button | It only appears when the app opens the page. Press **Open the page again** in the app, or use **Save plan**. |
| The page says the app is not answering | Open the app again and press **Open the page again**. |
| The car is cut off in an upright clip | Choose the side to keep under that moment, or show it all. See [upright clips](#upright-clips). |
| You can't open a clip, or Windows says you need permission | Clips made before 1.6.0 could be missing it. Right-click the clip, choose **Properties**, **Security**, **Advanced**, then **Enable inheritance**. |
| Building is slow | A full-quality clip can take several minutes, and a long one much more. The percentage shows how far it is. Check it with `--draft` first. An NVIDIA graphics card makes it much quicker, and is used by itself. |
| The picture breaks up or looks wrong after building with a graphics card | Update the card's driver, or build with [`--processor`](#make-build-a-clip). |
