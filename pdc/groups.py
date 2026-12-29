"""Non-recursive media grouping. Never infer that two related files are duplicates."""

import os
import re
from collections import defaultdict
from pathlib import Path

from . import core as C

MEDIA = C.IMAGE_EXT | C.MOVIES | C.RAW_EXT
ALL = MEDIA | C.SIDE
ID = re.compile(
    rb"(?<![0-9a-f])([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})(?![a-f0-9])", re.IGNORECASE
)


def stem(name):
    p = Path(name)
    if name.casefold().endswith(".supplemental-metadata.json"):
        return Path(name[: -len(".supplemental-metadata.json")]).stem.casefold()
    if p.suffix.lower() in C.SIDE and Path(p.stem).suffix.lower() in MEDIA:
        p = Path(p.stem)
    return p.stem.casefold()


def hints(folder, name):
    # Bounded hints only. These cannot certify the identity of an Apple asset.
    with C.open_photo(folder, name) as f:
        header = f.read(131072)
        if os.fstat(f.fileno()).st_size > 131072:
            f.seek(max(131072, os.fstat(f.fileno()).st_size - 131072))
            header += f.read(131072)
    return {i.lower() for i in ID.findall(header)}


def rank(name):
    ext = Path(name).suffix.lower()
    return (
        0 if ext in C.IMAGE_EXT else 1 if ext in C.RAW_EXT else 2 if ext in C.MOVIES else 3,
        name.casefold(),
        name,
    )


def collect(folder, names):
    bucket = defaultdict(list)
    unknown = set()
    for n in names:
        if C.ignored(n):
            continue
        if Path(n).suffix.lower() in ALL:
            bucket[stem(n)].append(n)
        else:
            unknown.add(stem(n))
            if Path(Path(n).stem).suffix.lower() in MEDIA:
                unknown.add(stem(Path(n).stem))
    flagged = set()
    # A renamed clip may belong to another still. Ambiguous sets stay in place.
    clips = [
        k
        for k, l in bucket.items()
        if any(Path(n).suffix.lower() == ".mov" for n in l)
        and not any(Path(n).suffix.lower() in C.IMAGE_EXT for n in l)
    ]
    if clips:
        stills = [
            k
            for k, l in bucket.items()
            if any(Path(n).suffix.lower() in {".heic", ".heif", ".jpeg", ".jpg"} for n in l)
            and not any(Path(n).suffix.lower() in C.MOVIES for n in l)
        ]
        if stills:
            ids = defaultdict(set)
            for k in clips + stills:
                try:
                    for hint in hints(folder, min(bucket[k], key=rank)):
                        ids[hint].add(k)
                except (ValueError, OSError):
                    flagged.add(k)
            for keys in ids.values():
                if len(keys) > 1:
                    flagged.update(keys)
    for key, files in sorted(bucket.items()):
        files.sort(key=rank)
        ext = [Path(f).suffix.lower() for f in files]
        reason = ""
        if not set(ext) & MEDIA:
            reason = "Begleitdatei ohne Hauptaufnahme"
        elif key in unknown:
            reason = "Unbekannte Begleitdatei mit gleichem Namen"
        elif key in flagged:
            reason = "Möglicher Zusammenhang bei unterschiedlichen Dateinamen"
        elif len(set(ext)) != len(ext) or len(files) > 24:
            reason = "Mehrdeutige Gruppe"
        elif any(sum(e in group for e in ext) > 1 for group in (C.IMAGE_EXT, C.RAW_EXT, C.MOVIES)):
            reason = "Mehrere Hauptdateien je Formatgruppe"
        yield files, reason


def catalog_path(path):
    return any(C.ignored(n) or n.casefold() in C.EXTERNAL for n in Path(path).parts)


def current(folder, names):
    expected = set(names)
    wanted = {stem(n) for n in expected}
    with os.scandir(folder) as it:
        found = set()
        for item in it:
            n = item.name
            if C.ignored(n):
                continue
            if stem(n) in wanted or (
                Path(n).suffix.lower() not in ALL
                and Path(Path(n).stem).suffix.lower() in MEDIA
                and stem(Path(n).stem) in wanted
            ):
                found.add(n)
    if found != expected:
        raise ValueError("Gruppe verändert. Erneut prüfen.")
