# Scrapbook

**Sort your photo folders and flip through them like an album.**

Scrapbook is a free app for your own computer. It sorts a messy folder of photos and videos into dated folders, then shows them as a scrapbook. There is no account, and nothing is uploaded.

![A scrapbook open on a year page, with a taped photo for each month. Sample photos.](docs/album.jpg)

## What it does

- **Sort:** pick a messy folder, see every folder it would make, then copy or move. Every copy is checked, and existing files are never replaced.
- **Album:** turn through years, months and days. Name a day or a trip, and the real folder is renamed too. Rename it in File Explorer, and the album follows.
- **Fix wrong dates:** the photo moves to the right folder. The file itself isn't edited.
- **Find things:** search by name, date or camera. See this day in past years.
- **Clean up:** exact duplicates, old screenshots, large videos, and what takes up space. One copy of a duplicate always stays.
- **Undo:** sorting, names, dates and deleted photos are all in History. Deleted files go to the Recycle Bin.
- **Also:** favorites, covers, a slideshow, copying chosen photos to a new folder, and printing a page as a PDF or picture.

## Install

You need [Python 3.12 or newer](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads).

```
python -m pip install "git+https://github.com/enzocrnt/scrapbook"
python -m scrapbook shortcut
```

The second line puts a Scrapbook icon on the desktop and in the Start menu (Windows). On macOS and Linux, open it with `python3 -m scrapbook`.

Try it on a copy of a small folder first.

## How it works

The folders are the album. Scrapbook keeps only its own settings, history, favorites and small previews in your app folder. If you stop using it, your photos are still neatly sorted.

It's written in Python with a page in plain HTML, CSS and JavaScript, shown in its own window. A small server on your own computer connects the two. It only answers its own page, using a new secret each time the app opens.

What keeps files safe, each with its own test:

- A copy gets a temporary name, is compared with the first file, and only then gets its real name.
- Every file is written down before and after it's handled, so Undo still works after a crash.
- The result is exactly what the preview showed. A file that changed since then is skipped.

## Limits

- It has been used on Windows with generated photos. macOS and Linux only have the automatic tests so far.
- Fixing a date doesn't change the date inside the photo, so other apps still show the old one.
- Some video types can't play inside Scrapbook. They open in your own video player instead.

## For developers

```
python tools/test.py                 # every test, side by side
python -m scrapbook serve            # the pages in a browser
python tools/sample_folder.py "C:\Scrapbook try"   # a messy folder of generated photos
python tools/build_site.py           # the website and demo, into _site
```

`python -m scrapbook --help` lists the terminal commands. [PLAN.md](PLAN.md) has the plan and the safety rules, and [mockup](mockup) has the design.

Page sounds by Voltiment555 (CC0). Fonts: Special Elite (Apache 2.0), Reenie Beanie and Atkinson Hyperlegible (Open Font License), with their licenses in [scrapbook/web/fonts](scrapbook/web/fonts). Scrapbook itself has the MIT license.
