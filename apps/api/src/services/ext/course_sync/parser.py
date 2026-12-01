"""Read the IDSR course layout into a source snapshot, without importing it."""

import hashlib
import io
import os
import posixpath
import re
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Literal

import yaml

from src.services.ext.content_tools.markdown import scan_image_sources

Category = Literal["pdf", "knowledge", "html", "avatar", "assignment"]
MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_ZIP_ENTRIES = 2000
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".webp")
DIRECTORIES = {
    "01_课件PDF": {".pdf": "pdf"},
    "02_讲课讲义": {".md": "knowledge", ".markdown": "knowledge", ".pdf": "pdf"},
    "03_知识点": {".md": "knowledge", ".markdown": "knowledge"},
    "04_数字人": {".md": "avatar", ".markdown": "avatar", ".txt": "avatar"},
    "05_音视频": {},
    "06_demo": {".html": "html", ".htm": "html"},
    "07_作业": {".md": "assignment", ".markdown": "assignment", ".txt": "assignment"},
}
CHAPTER = re.compile(
    r"^(?:第\s*([0-9]{1,4})\s*章|ch([0-9]{1,4})(?![0-9]))(?:[ _·.–—-]+(.*))?$",
    re.IGNORECASE,
)
HEADING = re.compile(r"^#[ \t]+(.+)$", re.MULTILINE)
MANIFEST_ASSETS = (
    ("avatar_script", "avatar", "04_数字人", "第{n}章 · 数字人串讲"),
    ("selftest", "selftest", "03_知识点", "第{n}章 · 翻卡自测"),
    ("pdf", "pdf", "01_课件PDF", "第{n}章 · 原版课件（PDF）"),
)
TEXT_LIMIT = 2 * 1024 * 1024


class SyncError(ValueError):
    pass


@dataclass
class SourceItem:
    path: str
    chapter: str
    name: str
    category: Category
    data: bytes
    content_hash: str
    images: dict[str, bytes] = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        digest = hashlib.sha256(bytes.fromhex(self.content_hash))
        for source, data in sorted(self.images.items()):
            digest.update(hashlib.sha256(source.encode()).digest())
            digest.update(hashlib.sha256(data).digest())
        return digest.hexdigest()


@dataclass
class SourceSnapshot:
    items: list[SourceItem]
    ignored: list[str]

    @property
    def size(self) -> int:
        payloads = {
            id(data): data
            for item in self.items
            for data in [item.data, *item.images.values()]
        }
        return sum(map(len, payloads.values()))


def relative_path(value: str) -> PurePosixPath:
    if (
        not value
        or len(value) > 1024
        or value.startswith("/")
        or "\\" in value
        or any(ord(char) < 32 for char in value)
        or any(part in {"", ".", ".."} for part in value.split("/"))
        or re.match(r"^[a-zA-Z]:", value)
    ):
        raise SyncError("Invalid relative path")
    return PurePosixPath(value)


def _read_file(stream, remaining: int) -> bytes:
    data = stream.read(remaining + 1)
    if len(data) > remaining:
        raise SyncError("Course content exceeds the unpacked size limit")
    return data


def read_zip(data: bytes) -> SourceSnapshot:
    if len(data) > MAX_ZIP_BYTES:
        raise SyncError("ZIP exceeds the upload size limit")
    files = {}
    remaining = MAX_UNCOMPRESSED_BYTES
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if len(archive.infolist()) > MAX_ZIP_ENTRIES:
                raise SyncError("ZIP contains too many entries")
            seen = set()
            for member in archive.infolist():
                path = relative_path(member.orig_filename.removesuffix("/"))
                if path in seen or stat.S_ISLNK(member.external_attr >> 16):
                    raise SyncError("ZIP contains duplicate paths or symbolic links")
                seen.add(path)
                if member.is_dir() or _hidden(path):
                    continue
                if _readable(path):
                    if member.file_size > remaining:
                        raise SyncError(
                            "Course content exceeds the unpacked size limit"
                        )
                    with archive.open(member) as stream:
                        files[path] = _read_file(stream, remaining)
                    remaining -= len(files[path])
                elif _in_course(path):
                    files[path] = b""
    except (OSError, RuntimeError, NotImplementedError, zipfile.BadZipFile) as exc:
        raise SyncError("Could not read the ZIP archive") from exc
    return _parse(files)


def read_directory(root: Path) -> SourceSnapshot:
    if not root.is_dir():
        raise SyncError("Course source directory does not exist")
    files = {}
    remaining = MAX_UNCOMPRESSED_BYTES
    count = 0

    def walk_error(error):
        raise error

    try:
        for directory, dirs, names in os.walk(root, onerror=walk_error):
            base = Path(directory)
            dirs[:] = [
                name
                for name in dirs
                if not _hidden(PurePosixPath(name)) and not (base / name).is_symlink()
            ]
            count += len(dirs) + len(names)
            if count > MAX_ZIP_ENTRIES:
                raise SyncError("Course directory contains too many entries")
            for name in names:
                full_path = base / name
                path = PurePosixPath(full_path.relative_to(root).as_posix())
                if (
                    _hidden(path)
                    or not _in_course(path)
                    or not stat.S_ISREG(full_path.lstat().st_mode)
                ):
                    continue
                if _readable(path):
                    with full_path.open("rb") as stream:
                        files[path] = _read_file(stream, remaining)
                    remaining -= len(files[path])
                else:
                    files[path] = b""
    except OSError as exc:
        raise SyncError("Could not read the course directory") from exc
    return _parse(files)


def _hidden(path: PurePosixPath) -> bool:
    return any(part.startswith(".") or part == "__MACOSX" for part in path.parts)


def _in_course(path: PurePosixPath) -> bool:
    return bool(DIRECTORIES.keys() & set(path.parts[:-1]))


def _readable(path: PurePosixPath) -> bool:
    for part in path.parts[:-1]:
        if part in DIRECTORIES:
            extension = path.suffix.lower()
            return (
                extension in DIRECTORIES[part]
                or extension in IMAGE_EXTS
                or path.name in {"chapter.yaml", "chapter.yml"}
            )
    return False


def read_text(data: bytes, path: str) -> str:
    if len(data) > TEXT_LIMIT:
        raise SyncError(f"Text file exceeds the size limit: {path}")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SyncError(f"Text file must use UTF-8: {path}") from exc


def _chapter_marker(value: str) -> tuple[int | None, str]:
    match = CHAPTER.match(value)
    if match:
        return int(match[1] or match[2]), (match[3] or "").strip()
    return None, ""


def _chapter_for(path: PurePosixPath) -> tuple[int | None, str]:
    for part in path.parts[1:-1]:
        number, title = _chapter_marker(part)
        if number is not None:
            return number, title if part.startswith("第") else ""
    number, _ = _chapter_marker(path.stem)
    return number, ""


def _source_reference(parent: PurePosixPath, name: str) -> PurePosixPath | None:
    if not name or "\\" in name or ":" in name or name.startswith("/"):
        return None
    try:
        return relative_path(posixpath.normpath(str(parent / name)))
    except SyncError:
        return None


def _chapter_metadata(files):
    chapters = {}
    folders = {}
    asset_chapters = {}
    page_titles = {}
    page_order = {}
    for path, data in sorted(files.items()):
        if path.parts[0] != "03_知识点" or path.name not in {
            "chapter.yaml",
            "chapter.yml",
        }:
            continue
        try:
            meta = yaml.load(read_text(data, str(path)), Loader=yaml.BaseLoader)
        except (yaml.YAMLError, RecursionError) as exc:
            raise SyncError(f"Invalid chapter metadata: {path}") from exc
        if not isinstance(meta, dict) or not re.fullmatch(
            r"[0-9]{1,4}", str(meta.get("chapter", ""))
        ):
            raise SyncError(f"Invalid chapter number: {path}")
        number = int(meta["chapter"])
        if number in chapters:
            raise SyncError(f"Duplicate chapter number: {number}")
        title = meta.get("title", "")
        if not isinstance(title, str):
            raise SyncError(f"Invalid chapter title: {path}")
        name = meta.get("platform_title") or f"第{number}章 {title}".strip()
        chapters[number] = _name(name, path)
        folders[path.parent] = number
        pages = meta.get("pages", [])
        if not isinstance(pages, list) or len(pages) > MAX_ZIP_ENTRIES:
            raise SyncError(f"Invalid chapter pages: {path}")
        for index, page in enumerate(pages):
            if not isinstance(page, dict) or not isinstance(page.get("file"), str):
                raise SyncError(f"Invalid page in chapter metadata: {path}")
            source = _source_reference(path.parent, page["file"])
            if source is None or not source.is_relative_to(path.parent):
                raise SyncError(f"Invalid page path in chapter metadata: {path}")
            page_order[source] = index
            if page.get("title"):
                page_titles[source] = _name(page["title"], path)
        display_titles = meta.get("titles", {})
        if not isinstance(display_titles, dict):
            raise SyncError(f"Invalid activity titles: {path}")
        for asset_field, key, directory, default_title in MANIFEST_ASSETS:
            if not meta.get(asset_field):
                continue
            value = meta[asset_field]
            source = _source_reference(path.parent, value) if isinstance(value, str) else None
            if source is None or source.parts[0] != directory:
                raise SyncError(f"Invalid {asset_field} path in chapter metadata: {path}")
            if source not in files:
                continue
            if source in asset_chapters:
                raise SyncError(f"Course file is listed in multiple chapters: {source}")
            asset_chapters[source] = number
            template = _name(display_titles.get(key, default_title), path)
            page_titles[source] = _name(template.replace("{n}", str(number)).replace("{title}", title), path)
    return chapters, folders, asset_chapters, page_titles, page_order


def _name(value, path) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value.strip()) > 200
        or any(ord(char) < 32 for char in value.strip())
    ):
        raise SyncError(f"Invalid title: {path}")
    return value.strip()


def _parse(files: dict[PurePosixPath, bytes]) -> SourceSnapshot:
    roots = {
        path.parts[:index]
        for path in files
        for index, part in enumerate(path.parts[:-1])
        if part in DIRECTORIES and not DIRECTORIES.keys() & set(path.parts[:index])
    }
    if len(roots) != 1:
        raise SyncError("Expected one course root with the numbered IDSR directories")
    root = next(iter(roots))
    files = {
        PurePosixPath(*path.parts[len(root) :]): data for path, data in files.items()
    }
    chapters, folders, asset_chapters, titles, page_order = _chapter_metadata(files)
    folder_titles = {}
    for path in sorted(files):
        number, title = _chapter_for(path)
        if number is not None and title:
            folder_titles.setdefault(number, _name(f"第{number}章 {title}", path))

    ordered = []
    ignored = []
    for path, data in sorted(files.items()):
        category = DIRECTORIES[path.parts[0]].get(path.suffix.lower())
        if not category:
            if path.suffix.lower() not in IMAGE_EXTS and not (
                path.parts[0] == "03_知识点"
                and (
                    path.name in {"chapter.yaml", "chapter.yml"} or "figs" in path.parts
                )
            ):
                ignored.append(str(path))
            continue
        number = asset_chapters.get(path)
        if number is None:
            number = next(
                (folders[parent] for parent in path.parents if parent in folders), None
            )
        if number is None:
            number, _ = _chapter_for(path)
        chapter = (
            chapters.get(number) or folder_titles.get(number) or f"第{number}章"
            if number is not None
            else "课程资料"
        )
        name = path.stem
        images = {}
        if category in {"knowledge", "avatar", "assignment"}:
            body = read_text(data, str(path))
            heading = HEADING.search(body)
            if category != "avatar" and heading:
                name = heading[1].strip()
            if category == "knowledge":
                for reference in scan_image_sources(body):
                    image = _source_reference(path.parent, reference)
                    if image in files and image.suffix.lower() in IMAGE_EXTS:
                        images[reference] = files[image]
        item = SourceItem(
            str(path),
            chapter,
            _name(titles.get(path, name), path),
            category,
            data,
            hashlib.sha256(data).hexdigest(),
            images,
        )
        ordered.append(
            (
                number or 0,
                list(DIRECTORIES).index(path.parts[0]),
                page_order.get(path, MAX_ZIP_ENTRIES),
                item,
            )
        )
    return SourceSnapshot(
        [row[-1] for row in sorted(ordered, key=lambda row: row[:3])], ignored
    )
