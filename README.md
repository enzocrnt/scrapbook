# Scrapbook

Sort your photo folders and flip through them like an album.

Scrapbook is a local app for Windows, macOS and Linux. It sorts a messy folder of photos and videos into dated folders, then shows them as a scrapbook. Your files stay on your own computer or hard drive.

**Status:** being built. The sorting part works from a terminal. The scrapbook window isn't built yet. The clickable mockup is `mockup/scrapbook.html`, and it uses painted sample photos.

```
python tools/sample_folder.py "C:\Scrapbook try"
python -m scrapbook sort "C:\Scrapbook try\Messy folder" "C:\Scrapbook try\Album"
python -m scrapbook undo 1
```

Needs Python 3.12 or newer with Pillow, pillow-heif and Send2Trash. Run the tests with `python -m unittest`.

- [PLAN.md](PLAN.md): what is being built, and in what order
- [mockup/versions](mockup/versions): every saved version of the design
