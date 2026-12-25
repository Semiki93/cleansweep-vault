import sys

if sys.platform == "win32":
    from . import windows as current
elif sys.platform.startswith("linux"):
    from . import linux as current
else:
    raise SystemExit("CleanSweep Vault supports Windows and Linux only.")
