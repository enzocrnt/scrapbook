"""Opens Scrapbook's window without a console, from any folder. The desktop icon runs this."""

import sys
from pathlib import Path

# Python looks for modules next to this file first. Scrapbook's own are found through the folder above.
sys.path[0] = str(Path(__file__).resolve().parent.parent)

from scrapbook.window import main  # noqa: E402

raise SystemExit(main())
