"""Fails unless the release tag matches the version of both packages."""

import json
import re
import sys
from pathlib import Path

root = Path(__file__).parent.parent
python = re.search(r'__version__ = "(.+)"', (root / "python/llmsafeguard/__init__.py").read_text("utf-8")).group(1)
javascript = json.loads((root / "package.json").read_text("utf-8"))["version"]
tag = sys.argv[1].removeprefix("v")
if not tag == python == javascript:
    sys.exit(f"The versions differ: tag {tag}, Python {python}, JavaScript {javascript}")
