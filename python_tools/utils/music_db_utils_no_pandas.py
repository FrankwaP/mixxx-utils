import sqlite3
from collections import Counter
from pathlib import Path
from shutil import copy
from time import strftime
from typing import Final
from urllib.parse import unquote

from .config import logger
from .dataclasses_files_utils import (
    delete_rows_db_table,
    open_table,
    update_db_with_table,
)
from .dataclasses_operations_utils import get_match_key
from .dataclasses_utils import (
    CrateRow,
    CrateTrackRow,
    CuesRow,
    LibraryRow,
    PlaylistRow,
    PlaylistTrackRow,
    Table,
    TrackAnalysisRow,
    TrackLocationsRow,
    TypeRow,
)

# columns used to relate the Mixxx and music player databases
# also used to detect duplicate entries which would crash the database
# due to a failed UNIQUE constraint

COLS_FOR_DUP: Final[tuple[str, str, str, str]] = (
    "tracknumber",
    "artist",
    "album",
    "title",
)


def open_table_error_handling(
    db_path: Path, query: str, row_type: type[TypeRow]
) -> Table[TypeRow]:
    try:
        return open_table(db_path, query, row_type)
    except sqlite3.OperationalError:
        raise sqlite3.OperationalError(
            "The Mixxx database cannot be opened!\n"
            "You probably have to fix the foreign key constraints.\n"
            "Please read the `fix_mixxx_db.md` file to do so."
        )


def _quit_if_duplicates(rows: Table[LibraryRow]):
    mtch = [get_match_key(r, COLS_FOR_DUP) for r in rows]
    cntr = Counter(mtch)
    cntr_ = {k: v for k, v in cntr.items() if v > 1}
    if cntr_:
        dups = [r for m, r in zip(mtch, rows) if m in cntr_]
        raise RuntimeError(
            "Duplicated tracks found! "
            "Please open Mixxx and clean them manually <3\n"
            f"{dups}"
        )


def _filter_stems(rows: Table[LibraryRow]) -> Table[LibraryRow]:
    out = Table(r for r in rows if r.comment is None or "stem" not in r.comment.lower())
    diff = len(rows) - len(out)
    if diff:
        logger.info("Filtered out %d tracks with STEM in comments", diff)
    return out


def open_mixxx_library(db_path: Path, *, quit_if_duplicates: bool) -> Table[LibraryRow]:
    rows = open_table_error_handling(db_path, "library", LibraryRow)
    if quit_if_duplicates:
        _quit_if_duplicates(rows)
    rows = _filter_stems(rows)
    return rows


def open_mixxx_track_locations(
    db_path: Path, *, existing_tracks: bool, missing_tracks: bool
) -> Table[TrackLocationsRow]:
    rows = open_table_error_handling(db_path, "track_locations", TrackLocationsRow)

    if existing_tracks and missing_tracks:
        return rows
    if existing_tracks:
        word = "missing"
        log = logger.warning
    elif missing_tracks:
        word = "existing"
        log = logger.debug
    else:
        raise RuntimeError("You do not want to return existing nor missing tracks ?!")

    out: Table[TrackLocationsRow] = Table()
    for r in rows:
        tloc = r.location
        if Path(tloc).exists() == existing_tracks:
            out.append(r)
        else:
            log("Removing entry with %s location: %s", word, tloc)

    return out


def open_mixxx_cues(db_path: Path, *, only_hot_cues: bool) -> Table[CuesRow]:
    rows = open_table_error_handling(db_path, "cues", CuesRow)
    if only_hot_cues:
        rows = Table(row for row in rows if row.hotcue is not None and row.hotcue >= 0)
    return rows


def open_mixxx_track_analysis(db_path: Path) -> Table[TrackAnalysisRow]:
    return open_table_error_handling(db_path, "track_analysis", TrackAnalysisRow)


def open_mixxx_playlists_with_tracks(
    db_path: Path,
    *,
    filter_hidden: bool,
    add_crates_as_playlist: bool,
    crate_suffix: str,
) -> tuple[Table[PlaylistRow], Table[PlaylistTrackRow]]:
    # this tool is used to handle adding crates as playlist
    rows_playlists = _open_mixxx_playlists(db_path, filter_hidden)
    rows_playlist_tracks = _open_mixxx_playlist_tracks(db_path)
    playlist_ids = {row.id for row in rows_playlists}
    rows_playlist_tracks = Table(
        row for row in rows_playlist_tracks if row.playlist_id in playlist_ids
    )

    if add_crates_as_playlist:
        rows_crates = _open_mixxx_crates(db_path, filter_hidden)
        rows_crate_tracks = _open_mixxx_crate_tracks(db_path)
        crate_ids = {row.id for row in rows_crates}
        rows_crate_tracks = Table(
            row for row in rows_crate_tracks if row.crate_id in crate_ids
        )
        playlist_id_increment = max((row.id for row in rows_playlists), default=0)
        rows_playlists.extend(
            _crates_to_playlists(
                rows_crates,
                idx_increment=playlist_id_increment,
                suffix=crate_suffix,
            )
        )
        rows_playlist_tracks.extend(
            _crate_tracks_to_playlist_tracks(
                rows_crate_tracks, idx_increment=playlist_id_increment
            )
        )

    return rows_playlists, rows_playlist_tracks


def _open_mixxx_playlists(db_path: Path, filter_hidden: bool) -> Table[PlaylistRow]:
    rows = open_table_error_handling(db_path, "Playlists", PlaylistRow)
    if filter_hidden:
        rows = Table(row for row in rows if row.hidden == 0)
    return rows


def _open_mixxx_playlist_tracks(db_path: Path) -> Table[PlaylistTrackRow]:
    return open_table_error_handling(db_path, "PlaylistTracks", PlaylistTrackRow)


def _open_mixxx_crates(db_path: Path, filter_hidden: bool) -> Table[CrateRow]:
    rows = open_table_error_handling(db_path, "crates", CrateRow)
    if filter_hidden:
        rows = Table(row for row in rows if row.show == 1)
    return rows


def _open_mixxx_crate_tracks(db_path: Path) -> Table[CrateTrackRow]:
    return open_table_error_handling(db_path, "crate_tracks", CrateTrackRow)


def _crates_to_playlists(
    rows_crates: Table[CrateRow], idx_increment: int, suffix: str
) -> Table[PlaylistRow]:
    playlist: Table[PlaylistRow] = Table()
    for row in rows_crates:
        playlist.append(
            PlaylistRow(
                id=row.id + idx_increment,
                name=row.name + suffix,
                position=None,
                hidden=1,
                date_created=None,
                date_modified=None,
                locked=row.locked,
            )
        )
    return playlist


def _crate_tracks_to_playlist_tracks(
    rows_crate_tracks: Table[CrateTrackRow], idx_increment: int
) -> Table[PlaylistTrackRow]:
    rows_playlist_tracks: Table[PlaylistTrackRow] = Table()
    for crate_track in rows_crate_tracks:
        rows_playlist_tracks.append(
            PlaylistTrackRow(
                id=0,
                track_id=crate_track.track_id,
                playlist_id=crate_track.crate_id + idx_increment,
                position=0,
                pl_datetime_added=None,
            )
        )
    return rows_playlist_tracks


def file_url_to_path(file_url: str) -> str:
    assert isinstance(file_url, str), f"Error: expected a string, got {type(file_url)}"
    return unquote(file_url).replace("file://", "")


def create_mixxx_db_backup(db_path: Path) -> None:
    now = strftime("%y%m%d.%H%M%S")
    backup = db_path.with_suffix(db_path.suffix + ".bak." + now)
    copy(db_path, backup)
    logger.info(f"Backup created: {backup}")


def update_mixxx_db_with_table(
    *,
    db_path: Path,
    db_table_name: str,
    table: Table[TypeRow],
    set_cols: list[str],
    where_cols: list[str],
) -> None:
    if not table:
        return
    create_mixxx_db_backup(db_path)
    update_db_with_table(db_path, db_table_name, table, set_cols, where_cols)


def delete_rows_mixxx_db_table(
    *,
    db_path: Path,
    db_table_name: str,
    table: Table[TypeRow],
    where_cols: list[str],
) -> None:
    if not table:
        return
    create_mixxx_db_backup(db_path)
    delete_rows_db_table(db_path, db_table_name, table, where_cols)
