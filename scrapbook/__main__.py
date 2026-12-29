"""Open Scrapbook: python -m scrapbook. Sorting also works from a terminal: python -m scrapbook sort FROM TO"""

import argparse
import sys

from . import layout, plan, scan, transfer
from .history import Busy, History


def many(n, word="file"):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def size(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:,.0f} {unit}" if unit == "bytes" else f"{n:,.1f} {unit}"
        n /= 1024


def show(made):
    print(f"\nFrom  {made.source}\nTo    {made.album}\n")
    for folder, count in made.folders().items():
        print(f"  {folder}  ({many(count)})")
    print(f"\n{many(len(made.going))} to {made.mode}.")
    for title, rows in (
        ("Already in the album, or the same as another file. These stay where they are", 
         [f"{i.file.rel}  =  {i.same_as}" for i in made.duplicates]),
        ("No date found inside these, so the day they were last changed is used", [i.file.rel for i in made.guesses]),
        ("Left alone", [f"{name}: {why}" for name, why in made.left]),
    ):  # fmt: skip
        if rows:
            print(f"\n{title} ({len(rows):,}):")
            print("\n".join(f"  {row}" for row in rows[:12]))
            if len(rows) > 12:
                print(f"  and {len(rows) - 12:,} more")
    if made.needs:
        print(f"\nNeeds {size(made.needs)}. {size(made.free)} is free.")


def progress(done, total):
    if done == total or done % 25 == 0:
        print(f"\r  {done:,} of {total:,}", end="\n" if done == total else "", flush=True)


def report(history, run):
    details, counts = history.run(run), history.counts(run)
    print(f"\nNumber {run}: {details['state']}. {many(counts.get('done', 0))} done. {details['note']}".rstrip())
    for file in history.files(run, "skipped", "failed"):
        print(f"  {file['old']}: {file['note']}")


def sure(question):
    return input(f"\n{question} Type yes: ").strip().lower() == "yes"


def main(args=None):
    parser = argparse.ArgumentParser(prog="scrapbook", description="Sorts photos and videos into dated folders.")
    commands = parser.add_subparsers(dest="command")
    for name, about in (("preview", "show what would happen, and change nothing"), ("sort", "preview, ask, then sort")):
        command = commands.add_parser(name, help=about)
        command.add_argument("source", metavar="FROM")
        command.add_argument("album", metavar="TO")
        command.add_argument("--layout", choices=sorted(layout.PRESETS), default="month")
        command.add_argument("--move", action="store_true", help="move instead of copy")
    commands.add_parser("history", help="list what was done")
    commands.add_parser("shortcut", help="put an icon on the desktop and in the Start menu (Windows)")
    commands.add_parser("serve", help="show the pages in a browser, for working on Scrapbook").add_argument("--port", type=int, default=8790)
    for name, about in (("undo", "put things back"), ("remove-old", "clear the old folder after a copy")):
        commands.add_parser(name, help=about).add_argument("number", type=int)
    args = parser.parse_args(args)
    if args.command is None:
        from . import window

        return window.run()
    if args.command == "serve":
        from . import window

        return window.serve(args.port)

    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")  # a name the terminal can't show must not stop the app
    try:
        if args.command == "shortcut":
            from . import shortcut

            print("Made:\n" + "\n".join(f"  {path}" for path in shortcut.make()))
            return 0
        if args.command == "preview":
            show(prepare(args))
            print("\nNothing was changed. This was only a preview.")
            return 0
        with History() as history:
            return run_command(args, history)
    except (plan.Refused, layout.BadLayout, Busy) as problem:
        print(problem, file=sys.stderr)
    except scan.FolderMissing as folder:
        print(f"{folder} can't be reached. Check that its drive is plugged in.", file=sys.stderr)
    except KeyError as number:
        print(f"There is no number {number} in the history.", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nStopped. Finished files are kept, and Undo still works.", file=sys.stderr)
    return 1


def prepare(args):
    print("Looking through both folders...")
    return plan.make(args.source, args.album, layout.PRESETS[args.layout], "move" if args.move else "copy")


def run_command(args, history):
    if args.command == "history":
        for run in history.runs():
            counts = ", ".join(f"{n:,} {state}" for state, n in history.counts(run["id"]).items())
            print(f"{run['id']:>4}  {run['started']}  {run['kind']}  {run['state']}  ({counts})\n      {run['album']}")
        return 0
    if args.command == "sort":
        made = prepare(args)
        show(made)
        if not made.going:
            print("\nThere is nothing new to sort.")
            return 0
        if not sure(f"{made.mode.title()} {many(len(made.going))}?"):
            print("Nothing was changed.")
            return 0
        run = transfer.sort(made, history, progress)
        report(history, run)
        print(f"To undo it: python -m scrapbook undo {run}")
        if made.mode == "copy":
            print(f"To clear the old folder: python -m scrapbook remove-old {run}")
        return 0
    details = history.run(args.number)
    if args.command == "undo":
        if not sure(f"Undo number {args.number} ({details['kind']}, {details['started']})?"):
            print("Nothing was changed.")
            return 0
        left = transfer.undo(args.number, history, progress)
        print(f"\nNumber {args.number}: {history.run(args.number)['state']}.")
        for file, why in left:
            print(f"  {file}: {why}")
        return 0
    if not sure("Check every copy again, then send the old files to the Recycle Bin?"):
        print("Nothing was changed.")
        return 0
    report(history, transfer.remove_old(args.number, history, progress))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
