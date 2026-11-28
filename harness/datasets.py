"""Materialize the original CoSQL files used in the experiments."""
import argparse
import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
DATABASES = json.loads((HERE / "data" / "manifest.json").read_bytes())


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def databases(root=None):
    """An explicit directory must contain originals. Populate the bundled cache atomically."""
    bundled = root is None
    root = Path(root or HERE.parent / ".rsi" / "database").expanduser().resolve()
    if bundled:
        archive = HERE / "data" / "cosql-original.zip"
    for name, expected in DATABASES.items():
        relative = name + "/" + name + ".sqlite"
        target = root / relative
        if target.is_file() and digest(target) == expected:
            continue
        if not bundled:
            raise ValueError(f"Missing original or checksum mismatch: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            partial = Path(tmp.name)
            try:
                with zipfile.ZipFile(archive) as source, source.open(relative) as data:
                    shutil.copyfileobj(data, tmp)
            finally:
                tmp.close()
        if digest(partial) != expected:
            raise ValueError(f"Packaged database checksum mismatch: {name}")
        os.replace(partial, target)
    return root


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-root", type=Path)
    print(databases(parser.parse_args().database_root))
