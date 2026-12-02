import sys
from pathlib import Path
from . import render_views

for p in render_views(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 768):
    print(p)
