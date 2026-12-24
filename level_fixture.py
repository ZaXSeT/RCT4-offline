"""Create a private test-only copy one XP below a level gate. No device access."""
import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import backup


FOLDER = Path(__file__).resolve().parent / "build" / "fixtures"


def fixture(data, next_level):
    if type(next_level) is not int or not 4 <= next_level <= 84:
        raise ValueError("The next level must be between 4 and 84.")
    park = backup._restore_park(data)
    snapshot = json.loads(data)
    snapshot["park"] = park
    # ParkRules.levelThreshold uses the current level's cumulative XP row.
    current = next_level - 1
    n = current - 2
    threshold = 100 + 150 * n + 5 * n * (n - 1)
    park["player_data"].update(level=current, xp_points=threshold - 1)
    return backup.validate(json.dumps(snapshot, ensure_ascii=False, allow_nan=False,
                                      separators=(",", ":")).encode("utf-8"))


def create(source, next_level):
    with source.open("rb") as stream:
        payload = fixture(stream.read(backup.LIMIT + 1), next_level)
    if FOLDER.resolve() != FOLDER.absolute():
        raise ValueError("Use a local fixtures directory without redirects.")
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Exclusive creation also protects an existing fixture on a name collision.
    output = NamedTemporaryFile(dir=FOLDER, prefix=f"test-only-level-{next_level}-",
                                suffix=".json", delete=False)
    path = Path(output.name)
    try:
        with output:
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Complete first-park export from backup.py")
    parser.add_argument("--next-level", type=int, required=True, metavar="4..84")
    args = parser.parse_args()
    if not 4 <= args.next_level <= 84:
        parser.error("--next-level must be between 4 and 84")
    try:
        print(create(args.source, args.next_level))
    except (OSError, ValueError, RecursionError) as error:
        parser.error(f"Cannot prepare the test fixture ({type(error).__name__}). Check the export and output folder.")


if __name__ == "__main__":
    main()
