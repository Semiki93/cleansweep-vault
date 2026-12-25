"""Collects the licenses of everything packed into the app: python licenses.py OUTPUT PACKAGE..."""
import importlib.metadata
import pathlib
import sys
import sysconfig

output, packages = pathlib.Path(sys.argv[1]), sys.argv[2:]
places = [pathlib.Path(sys.base_prefix, "LICENSE.txt"), pathlib.Path(sysconfig.get_path("stdlib"), "LICENSE.txt")]
python = next(p for p in places if p.exists())
parts = [("Python " + sys.version.split()[0], python.read_text(encoding="utf-8"))]
for package in packages:
    info = importlib.metadata.distribution(package)
    texts = [f.locate().read_text(encoding="utf-8", errors="replace") for f in info.files or []
             if ".dist-info" in str(f) and f.name.upper().startswith(("LICENSE", "LICENCE", "COPYING"))]
    if not texts:
        sys.exit(f"No license file found for {package}")
    parts.append((f"{package} {info.version}", "\n".join(texts)))
output.write_text("CleanSweep Vault includes the following software.\n" + "".join(
    f"\n{'=' * 70}\n{name}\n{'=' * 70}\n\n{text.strip()}\n" for name, text in parts), encoding="utf-8")
