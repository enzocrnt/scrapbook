# Scrapbook: plan for v1.0.0

**Status, December 29, 2026: all six steps are built and pushed. Enzo is trying the app. Still to decide: bundling the three fonts, and publishing the demo website and version 1.0.0.** This replaces the Project Time Capsule rebuild plan.

**Repo:** https://github.com/enzocrnt/scrapbook Enzo allowed commits and pushes to `main` during this build. Ask before publishing the website, a release or a download.

## What it is

An app that sorts a messy folder of photos and videos into dated folders and shows the result as a scrapbook. Everything stays on the person's own computer or hard drive: no accounts, uploads or online storage.

**The folders are the album.** Naming a day or trip in Scrapbook renames the real folder. Renaming it in File Explorer changes the album. If someone stops using the app, their photos are still neatly sorted.

## What version 1 does

| Page | What it does |
| --- | --- |
| **Album** (opens first) | Years, months, days and trips. Search, camera filter, On this day, slideshow, photo viewer, covers, Print a page. Name days and trips, fix wrong dates, copy to a folder. |
| **Favorites** | Photos marked with a heart |
| **Sort** | Messy folder to album: pick folders, see before and after, then copy or move |
| **Clean up** | Exact duplicates, screenshots over a year old, videos over 500 MB, and what takes up space |
| **History** | Every change, with Undo |

### Look and sound (mockup v20)

- **Icon:** a taped instant photo with a transparent background. `assets/icon.svg` is the main one, `icon-small.svg` is a simpler version for 32 pixels and below, and `icon.ico` holds every Windows size.
- **Bookmarks:** Album, Favorites, Sort, Clean up, History. American spelling. They look like cut paper.
- **Year tabs:** made from the photos, never from a fixed list. A year appears with its first photo and disappears when its last one is removed or moved. Someone in 2040 with photos from 2038 to 2040 sees only those three tabs.
  - The newest year is always at the far right, and the album opens on it.
  - At most four year tabs show (three in a narrow window). With more years, the older ones go under **Earlier**, grouped by decade. When an older year is open, its number replaces the word Earlier.
  - **All** shows every year's cover. It's hidden when there is only one year.
  - The same list of years is used by All, On this day, space used and search.
- **Sounds (mockup v14):** real book-page recordings by Voltiment555 (CC0, details in `assets/sounds/CREDITS.md`). A page turn, a soft pat for bookmarks and a small flick for years. The same clip never plays twice in a row. One switch turns them off, and the choice is remembered. Page turns use a mix of all five recordings. Sounds made by code were tried and rejected.

### Deleting a photo

- The photo viewer has **Delete**, and the Delete key does the same. It asks "Are you sure you want to delete this photo?" with **Keep it** selected first.
- **Don't ask me again** in that message, or **Ask before deleting a photo** in Settings, turns the question off. It's on by default, and the choice is remembered.
- The file goes to the Recycle Bin and the next photo opens. **Undo** shows for 8 seconds, and History can bring it back later. Photos deleted in one sitting are one line in History.
- Some deletes always ask, whatever the setting: Clean up, because it can remove many files at once, and drives with no Recycle Bin, where the message says the file will be gone for good.

### Settings

A small menu at the top right, drawn as a taped page from a lined notebook with pencil ticks. New menus and messages should look like paper too, never plain boxes. It holds: ask before deleting a photo, page and tab sounds, and page turning movement. All are remembered.

### Demo website

- `mockup/scrapbook.html` and its painted sample photos are kept for the demo website, so visitors can try Scrapbook before installing it. Don't delete either one, even after the real app is built.
- Visitors can use the same choices as now, such as trying a short or long album. **Mockup options** becomes **Demo options**.
- It must say clearly that the photos are samples and that nothing on the visitor's computer is read or changed.
- When the real app's look changes, update the demo to match.
- The real app starts empty. It never includes the sample photos or sample years.
- Ask before putting the website online.

### Big screens

The whole book grows to fit the window: pages, text, photos, tabs and buttons together, up to 2.4 times. On very wide monitors it fills the height and leaves wood on both sides. Small windows and phones keep their own layout.

### Folder layouts

| Choice | Example |
| --- | --- |
| **Year > Month (default)** | `2026 / 2026-04 April` |
| Year > Month > Date | `2026 / 2026-04 April / 2026-04-04 Island hopping` |
| Enzo's layout | `2026 / 04-00-2026 (Apr. 2026) / Pics` and `Vids` |
| Custom | Levels and date format chosen by the person, with a live example |

- Videos, screenshots and chat photos can have their own folders, with names the person chooses.
- An existing month folder is reused, even if extra words were added to its name.
- A named day gets its own folder. A trip is one folder in the month it starts, such as `2026-04-03 to 04-06 Beach week`, with its days inside.
- Filenames stay the same, except for `_2` when two different files share a name.

### Copy or move

- Copy is always the starting choice. Move is never remembered.
- After a checked copy, the app offers **Remove from old folder** or **Keep both**. Removing is also available later in History.
- A file is only removed if its copy still exists and is identical. It goes to the Recycle Bin.

## Safety rules (each one gets a test)

1. Nothing runs without a From and To folder. System folders, the app's own folder, and the same folder for both are refused.
2. Only photos, videos and their companion files are touched. Everything else is listed as left alone.
3. The app does exactly what the preview showed. A file that changed since then is skipped and reported.
4. A copy gets a temporary name, is checked, then gets its real name. A move to another drive removes the first file only after that check.
5. Nothing is ever overwritten, including during Undo and renaming.
6. Every file is recorded before and after it is handled, so Undo still works after Stop, a crash or an unplugged drive.
7. One bad file is reported and the rest continue. A full or missing drive stops the run cleanly.
8. Undo skips files changed since. Undoing a copy sends the copies to the Recycle Bin only if the first files still exist.
9. Duplicates are matched by content, never by name. One copy always stays.
10. The app never writes inside a photo or video.
11. The local server only accepts requests from its own page.

## Choices I made (say so if you disagree)

- **Fixed dates:** the file moves to the right folder and Scrapbook remembers the date. The photo itself isn't changed, so other apps still show its old date.
- **Favorites and covers** are saved in Scrapbook's own data and follow a file when it is renamed or moved inside the app.
- **Year page:** opens as Six and six, with Calendar as the other choice. The other three trial layouts are dropped.
- **Which date is used:** the date in a phone-style filename, then the date taken, then another date in the filename, then the modified date. Files with only a modified date are listed before sorting.
- **Tools:** a plain Python web server, like offload's, shown in its own window. Needs Pillow, pillow-heif, Send2Trash and pywebview, which are already on Enzo's computer. Tests use Python's built-in `unittest`.

## Not in version 1

- **Notes:** undecided. The idea is a `Notes.txt` in the day or trip folder, so it also works in File Explorer. It can be added later without changing anything else.
- Also later: Google Takeout, dark mode and a one-file `.exe`.
- Turned down: pulling files from a phone, hard drive tracking, morning/afternoon/evening groups, an Unsure dates filter and comparing similar shots.

## Code layout

```
scrapbook/
  dates.py      when a file was taken          from Reroll dates.py, offload exif.py
  media.py      file types and companions      from offload media.py
  layout.py     folder names, days and trips   from offload planner.py
  scan.py       finds files, remembers them    from Reroll media_index.py
  plan.py       what goes where, duplicates
  transfer.py   checked copy and move          from offload copier.py, hashing.py
  bin.py        Recycle Bin and clean up       from Reroll recycle.py
  history.py    records and undo (SQLite)
  album.py      months, days, trips, search, favorites, covers
  thumbs.py     small preview pictures         from offload thumbs.py
  server.py     local web server               from offload server.py, browse.py
  window.py     app window, one at a time      from offload desktop.py, single.py
  settings.py   __main__.py
  web/          page, styles, scripts, icon, fonts
tests/   assets/   mockup/
```

Code is copied from `../offload/offload` and `../Reroll/reroll-launch-check/reroll`. Those projects are never edited. Fonts are bundled with the app so it works offline.

## Steps

1. **Early checks (done, both passed).** Dropping a folder gives its full path, tested with a simulated drop in a real window. With 20,000 generated files, listing took 2 seconds and reading dates 10. A day page's first 48 previews took 0.4 seconds and 1,000 took 6.5. Two things could change the design, so they come first: whether dropping a folder on the window gives its full path, and how fast 20,000 generated files and a 1,000-file day load.
2. **Sorting engine (built).** Rules 1 to 10 have tests. Rule 11 comes with the local server in step 3. Dates, layouts, scanning, preview, copy, move, history and Undo, with a test for every safety rule. 
3. **Album and Sort in the real window.** The mockup's look with real files. **Built.**
4. **Naming, trips and fixing dates.** These rename and move real folders, so they get their own round of tests. **Built.**
5. **Everything else.** Favorites, search, cameras, Clean up, copy to a folder, slideshow, On this day, covers, Print a page. **Built.**
6. **For other people.** The demo website made from the mockup, desktop icon, README, license, and tests on Windows, macOS and Linux. **Built, not published.** `python tools/build_site.py` makes the website.

## How we'll know it works

- Every safety rule has a passing test, plus one for each problem found in Project Time Capsule v2.4.
- The preview and the real result match on the same generated folder.
- The app is closed halfway through a move, reopened and undone, and every file comes back identical.
- One copy is edited and another deleted before Remove from old folder. Both first files must stay.
- The full flow is checked in the real window at several sizes, with no page errors.
- Tests only use generated files in temporary folders, never `D:` or real photos.

## Project Time Capsule

It stays as it is. Once Scrapbook is ready, its README gets a link and a note about the Undo bug, then it can be archived. Cleaning its Git history is a separate decision.
