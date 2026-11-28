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
CORE_DATABASES = json.loads((HERE / "data" / "manifest.json").read_bytes())
STUDY_DATABASES = json.loads((HERE / "data" / "study-manifest.json").read_bytes())
DATABASES = {**CORE_DATABASES, **STUDY_DATABASES}


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def databases(root=None, *, studies=False):
    """An explicit directory must contain originals. Populate the bundled cache atomically."""
    bundled = root is None
    root = Path(root or HERE.parent / ".rsi" / "database").expanduser().resolve()
    for name, expected in (DATABASES if studies else CORE_DATABASES).items():
        archive = HERE / "data" / ("study-original.zip" if name in STUDY_DATABASES else "cosql-original.zip")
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
    parser.add_argument("--studies", action="store_true", help="Include all databases used in the 4.2 study")
    args = parser.parse_args()
    print(databases(args.database_root, studies=args.studies))
