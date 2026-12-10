"""Entry point for ``python -m labeltwin``.

Output is UTF-8 whatever the console or redirection (Git Bash / a pipe would otherwise use cp1252 and fail
on Japanese text after the command's side effects were already saved).
"""
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):       # not a text stream (embedded runs)
        pass

from .cli import main  # noqa: E402

sys.exit(main())
