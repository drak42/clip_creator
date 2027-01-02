"""Take the pictures of the app for the guide: python tests/pictures.py FOLDER   (it needs a screen, and Pillow)"""
import sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tkinter as tk
from PIL import ImageGrab
import app, menu

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as t:
    menu.MEMORY = Path(t) / 'menu.json'                 # made-up folders, so nobody's own are shown
    menu.plans = lambda: plans
    plans = [Path(t) / 'Downloads' / n for n in ('plan.txt', 'plan (1).txt')]
    plans[0].parent.mkdir()
    for p in plans:
        p.write_text('')
    root = tk.Tk()
    a = app.App(root)
    root.geometry('+40+40')
    root.attributes('-topmost', True)

    def shot(name, status, text, far=0):
        a.status.set(status)
        a.bar['value'] = far
        a.log.configure(state='normal')
        a.log.delete('1.0', 'end')
        a.say(text)
        end = time.time() + 1.5
        while time.time() < end:
            root.update()
            time.sleep(.02)
        x, y, scale = root.winfo_rootx(), root.winfo_rooty(), 1
        screen = ImageGrab.grab()
        scale = screen.width / root.winfo_screenwidth()
        box = [round(n * scale) for n in (x, y, x + root.winfo_width(), y + root.winfo_height())]
        screen.crop(box).save(out / f'{name}.png', optimize=True)

    a.videos.set('~/Movies/GoPro Footage')
    a.star.set('rc cars')
    a.shun.set('walking behind a person')
    a.page_folder.set('work')
    shot('app-pick', 'Done', 'Looking through the videos\n6 videos, 48 pictures to take\n  48/48 pictures, 100%\n  48/48 pictures checked for rc cars, 100%\n  48/48 pictures checked for walking behind a person, 100%\n  20/20 starred moments followed, 100%\n', 100)
    a.tabs.select(1)
    for b in a.buttons:
        b.configure(state='disabled')
    a.stop_button.configure(state='normal')         # as it is while something is running
    shot('app-build', 'Building the clip: 42%, about 3 minutes left   (using the graphics card)',
         'Building the clip\nChecking 6 files...\nUsing: graphics card (NVIDIA GeForce RTX 2080 Super)\nBuilding 60 seconds from 15 moments...\n  42%, about 3 minutes left\n', 42)
    a.tabs.select(2)
    a.home.set('~/Movies/ClipDrop')
    a.fill({'focus': 'rc cars', 'avoid': 'walking behind a person', 'length': '40', 'title': 'River crawl', 'subtitle': 'Bush tracks and rocks', 'date': 'auto', 'place': 'auto', 'music': 'driving', 'look': 'film', 'transition': 'mix'})
    shot('app-watch', 'Watching...', 'Watching\nCopy videos and photos into ~/Movies/ClipDrop\nClips will appear in ~/Movies/ClipDrop/clips. Press Stop when you have finished.\n')
    root.destroy()
