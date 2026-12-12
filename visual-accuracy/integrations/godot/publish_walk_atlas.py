"""Допустити та передати атлас ходьби у фіксований каталог Godot."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from validate_sprite_for_import import EXIT_CODES, check_sprite_for_import, file_sha256


ATLAS_PATH = Path("sprites/VisualAccuracy/WalkAtlas.png")
DIRECTIONS = ("SW", "SE", "NW", "NE")


def compatible_layout(comparison):
    grid = comparison["grid"]
    directions = tuple(frame["expected_direction"] for frame in comparison["frames"][::4])
    return (grid["rows"] == grid["columns"] == 4 and grid["cell_size_px"] == [128, 128]
            and directions == DIRECTIONS and comparison["profile_checks"]["expected_pivot_px"] == [64, 112])


def publish_bytes(destination, data, digest):
    destination.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        with NamedTemporaryFile(dir=destination.parent, prefix=".walk-atlas-", delete=False) as output:
            pending = Path(output.name)
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        if os.name == "nt":
            pending.rename(destination)
        else:
            os.link(pending, destination)
        return "IMPORTED"
    except FileExistsError:
        if file_sha256(destination) != digest:
            raise OSError(f"У грі вже є інша затверджена версія: {destination}") from None
        return "ALREADY_PRESENT"
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def publish_walk_atlas(candidate, profile, history, game_dir):
    record = check_sprite_for_import(candidate, profile, history)
    result = {"status": record["status"], "destination": None, "validation": record,
              "publication": None, "error": None}
    if not record["admitted"]:
        return result
    if not compatible_layout(record["comparison"]):
        return {**result, "status": "FAILED", "error": "Сітка, напрямки або точка опори несумісні зі сценою."}
    try:
        project = game_dir.resolve()
        if not (project / "project.godot").is_file():
            raise OSError(f"Потрібен каталог проєкту Godot: {project}")
        destination = project / ATLAS_PATH
        if destination.resolve() != destination:
            raise OSError(f"Шлях до ігрового атласу містить перенаправлення: {destination}")
        data = candidate.read_bytes()
        digest = record["candidate"]["sha256"]
        if hashlib.sha256(data).hexdigest() != digest or not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise OSError("Кандидат змінився після перевірки або має формат, відмінний від PNG.")
        result["publication"] = publish_bytes(destination, data, digest)
        result["destination"] = str(destination)
    except OSError as error:
        result.update(status="ERROR", error=str(error))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--history-dir", type=Path, required=True)
    parser.add_argument("--game-dir", type=Path, required=True)
    args = parser.parse_args()
    result = publish_walk_atlas(args.image, args.profile, args.history_dir, args.game_dir)
    print(json.dumps(result, indent=2, allow_nan=False))
    return EXIT_CODES[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
