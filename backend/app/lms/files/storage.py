"""Blob storage drivers (local disk, database table, Cloudflare R2) and the public media URL builder."""
from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import tempfile
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import BinaryIO, Callable, Iterable, Optional, Union

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.config import settings
from app.db import session as db_session
from app.lms.core.models import utcnow
from app.lms.files.models import AssetBlob

logger = logging.getLogger(__name__)

IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
_KEY_RE = re.compile(r"^(img|priv)/([0-9a-f]{64})\.(webp|pdf|mp4|vtt)$")  # mp4/vtt: lesson videos, captions
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
COPY_CHUNK = 1024 * 1024  # bytes read at a time from a FileBlob


@dataclass(frozen=True)
class FileBlob:
    """A blob already on disk (an upload spooled by the multipart parser): `size` and `sha256` were computed while
    reading it in `COPY_CHUNK` pieces, and drivers copy it from `fh` with bounded memory (`BlobStorage.put_file`), so a
    large upload (lesson videos) is never held in memory whole."""
    fh: BinaryIO
    size: int
    sha256: str


def file_blob(fh: BinaryIO, *, max_bytes: Optional[int] = None,
              too_large: Optional[Callable[[], Exception]] = None) -> FileBlob:
    """Hash and measure a seekable file from its start in `COPY_CHUNK` pieces; raises `too_large()` as soon as more
    than `max_bytes` were read. Leaves `fh` at its start."""
    fh.seek(0)
    h, total = hashlib.sha256(), 0
    while True:
        chunk = fh.read(COPY_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if max_bytes is not None and total > max_bytes:
            raise (too_large() if too_large else ValueError("file too large"))
        h.update(chunk)
    fh.seek(0)
    return FileBlob(fh=fh, size=total, sha256=h.hexdigest())


BlobData = Union[bytes, FileBlob]


def blob_key(sha256: str, visibility: str = "public", extension: str = "webp") -> str:
    """Storage key of a stored blob: public `img/{sha}.webp`, private `priv/{sha}.webp`, PDF files `priv/{sha}.pdf`,
    lesson videos `priv/{sha}.mp4` and their captions `priv/{sha}.vtt`."""
    return f"{'priv' if visibility == 'private' else 'img'}/{sha256}.{extension}"


def _check_key(key: str) -> str:
    if not _KEY_RE.match(key):
        raise ValueError("invalid storage key")
    return key


class BlobStorage(ABC):
    """Synchronous content-addressed blob store. Keys come from blob_key()."""

    name = "base"

    @abstractmethod
    def put(self, key: str, data: bytes, mime: str, *, checked: bool = False) -> bool:
        """Idempotent; never overwrites an existing key. True when this call wrote a new object. `checked`: the
        caller has just seen exists() == False (drivers whose existence test costs an operation may skip it)."""

    def put_file(self, key: str, fh: BinaryIO, size: int, mime: str, *, checked: bool = False) -> bool:
        """`put` for a seekable file of `size` bytes (copied from its start). Drivers that can stream override this;
        the default reads the file into memory (the `db` driver: dev and tests only)."""
        fh.seek(0)
        return self.put(key, fh.read(), mime, checked=checked)

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def get(self, key: str) -> Optional[bytes]: ...

    def get_range(self, key: str, start: int, length: int) -> Optional[bytes]:
        """`length` bytes from offset `start` (fewer at the end). Drivers that can read a slice override this, so a
        video range request never loads the whole blob (LESSON_VIDEOS V3 dev stream)."""
        data = self.get(key)
        return None if data is None else data[start:start + length]

    def delete(self, key: str) -> int:
        """Remove a blob (orphan cleanup only); returns the bytes really removed (0: nothing deleted). Drivers that
        cannot do it safely leave it (r2)."""
        return 0

    def old_keys(self, cutoff_ts: float, limit: int) -> Iterable[str]:
        """Keys last written before `cutoff_ts` (epoch seconds), at most `limit`. Empty when unsupported (r2)."""
        return ()

    def public_url(self, key: str) -> Optional[str]:
        """None => the backend serves it through /media."""
        return None

    def presigned_get(self, key: str, ttl: int, filename: str, content_type: Optional[str] = None,
                      attachment: bool = False) -> Optional[str]:
        """None => the backend streams it."""
        return None


def _default_local_dir() -> str:
    if settings.LMS_LOCAL_STORAGE_DIR:
        return settings.LMS_LOCAL_STORAGE_DIR
    base = settings.LOCAL_UPLOAD_DIR or os.path.abspath(
        os.path.join(os.path.dirname(__file__), "../../../data/uploads")
    )
    return os.path.join(base, "lms")


class LocalBlobStorage(BlobStorage):
    name = "local"

    def __init__(self, root: Optional[str] = None):
        self.root = os.path.abspath(root or _default_local_dir())

    def _path(self, key: str) -> str:
        return os.path.join(self.root, *_check_key(key).split("/"))

    def put(self, key: str, data: bytes, mime: str, *, checked: bool = False) -> bool:
        return self._store(key, lambda out: out.write(data))

    def put_file(self, key: str, fh: BinaryIO, size: int, mime: str, *, checked: bool = False) -> bool:
        def _copy(out) -> None:
            fh.seek(0)
            shutil.copyfileobj(fh, out, COPY_CHUNK)

        return self._store(key, _copy)

    def _store(self, key: str, write: Callable[[BinaryIO], object]) -> bool:
        path = self._path(key)
        if os.path.exists(path):
            self._touch(path)
            return False
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                write(fh)
            try:
                os.link(tmp, path)  # atomic and exclusive: exactly one concurrent writer reports a new blob
                created = True
            except FileExistsError:
                self._touch(path)
                created = False
            except OSError:  # filesystem without hard links
                created = not os.path.exists(path)
                os.replace(tmp, path)
                return created
            os.unlink(tmp)
            return created
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    @staticmethod
    def _touch(path: str) -> None:
        try:
            os.utime(path)  # a re-put refreshes the age so the orphan sweep leaves it alone
        except OSError:
            pass

    def exists(self, key: str) -> bool:
        return os.path.isfile(self._path(key))

    def delete(self, key: str) -> int:
        path = self._path(key)
        try:
            size = os.path.getsize(path)
            os.unlink(path)
        except FileNotFoundError:
            return 0
        return size

    def old_keys(self, cutoff_ts: float, limit: int) -> Iterable[str]:
        out: list[str] = []
        for sub in ("img", "priv"):
            d = os.path.join(self.root, sub)
            try:
                names = os.listdir(d)
            except OSError:
                continue
            for name in names:
                path = os.path.join(d, name)
                try:
                    old = os.path.getmtime(path) < cutoff_ts
                except OSError:
                    continue
                if not old:
                    continue
                if name.endswith(".tmp"):  # abandoned partial write
                    try:
                        os.unlink(path)
                    except OSError:
                        pass
                    continue
                if _KEY_RE.match(f"{sub}/{name}"):
                    out.append(f"{sub}/{name}")
                    if len(out) >= limit:
                        return out
        return out

    def get(self, key: str) -> Optional[bytes]:
        try:
            with open(self._path(key), "rb") as fh:
                return fh.read()
        except FileNotFoundError:
            return None

    def get_range(self, key: str, start: int, length: int) -> Optional[bytes]:
        try:
            with open(self._path(key), "rb") as fh:
                fh.seek(start)
                return fh.read(length)
        except FileNotFoundError:
            return None


class DbBlobStorage(BlobStorage):
    """Blobs in `asset_blobs`. Uses its own connection and commits immediately, so the blob survives
    a rollback of the request session (orphans are harmless)."""

    name = "db"

    @staticmethod
    def _engine():
        return db_session.engine

    def put(self, key: str, data: bytes, mime: str, *, checked: bool = False) -> bool:
        sha = _KEY_RE.match(_check_key(key)).group(2)
        engine = self._engine()
        t = AssetBlob.__table__
        ins = (pg_insert if engine.dialect.name == "postgresql" else sqlite_insert)(t).values(
            key=key, sha256=sha, mime=mime, size=len(data), data=data, created_at=utcnow(),
        ).on_conflict_do_nothing(index_elements=[t.c.key])
        with engine.begin() as conn:
            created = conn.execute(ins).rowcount == 1
            if not created:  # a re-put refreshes the age so the orphan sweep leaves it alone
                conn.execute(t.update().where(t.c.key == key).values(created_at=utcnow()))
        return created

    def delete(self, key: str) -> int:
        t = AssetBlob.__table__
        with self._engine().begin() as conn:
            size = conn.scalar(select(t.c.size).where(t.c.key == _check_key(key)))
            if size is None:
                return 0
            res = conn.execute(delete(t).where(t.c.key == key))
        return int(size) if res.rowcount else 0

    def old_keys(self, cutoff_ts: float, limit: int) -> Iterable[str]:
        from datetime import datetime, timezone

        t = AssetBlob.__table__
        cutoff = datetime.fromtimestamp(cutoff_ts, tz=timezone.utc)
        with self._engine().connect() as conn:
            return [r[0] for r in conn.execute(select(t.c.key).where(t.c.created_at < cutoff).limit(limit))]

    def exists(self, key: str) -> bool:
        t = AssetBlob.__table__
        with self._engine().connect() as conn:
            return conn.execute(select(t.c.key).where(t.c.key == _check_key(key))).first() is not None

    def get(self, key: str) -> Optional[bytes]:
        t = AssetBlob.__table__
        with self._engine().connect() as conn:
            row = conn.execute(select(t.c.data).where(t.c.key == _check_key(key))).first()
        return None if row is None else bytes(row[0])

    def get_range(self, key: str, start: int, length: int) -> Optional[bytes]:
        from sqlalchemy import LargeBinary, func

        t = AssetBlob.__table__
        with self._engine().connect() as conn:
            row = conn.execute(select(func.substr(t.c.data, start + 1, length, type_=LargeBinary))
                               .where(t.c.key == _check_key(key))).first()
        return None if row is None else bytes(row[0] or b"")


class R2StorageService(BlobStorage):
    name = "r2"

    def __init__(self, client=None, bucket: Optional[str] = None, private_bucket: Optional[str] = None):
        self.bucket = bucket or settings.R2_BUCKET
        self._private_bucket = private_bucket
        if client is None:
            import boto3
            from botocore.config import Config

            if not (settings.R2_ACCOUNT_ID and settings.R2_ACCESS_KEY_ID and settings.R2_SECRET_ACCESS_KEY):
                raise RuntimeError("R2 driver selected but R2_ACCOUNT_ID / R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY are missing")
            client = boto3.client(
                "s3",
                endpoint_url=f"https://{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
                aws_access_key_id=settings.R2_ACCESS_KEY_ID,
                aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
                region_name="auto",
                config=Config(signature_version="s3v4"),
            )
        self.client = client

    def _bucket_for(self, key: str) -> str:
        if key.startswith("priv/"):
            priv = self._private_bucket or settings.R2_PRIVATE_BUCKET
            if not priv:
                raise RuntimeError("private_storage_unavailable")
            return priv
        return self.bucket

    @staticmethod
    def _missing(err) -> bool:
        code = str(getattr(err, "response", {}).get("Error", {}).get("Code", ""))
        status = getattr(err, "response", {}).get("ResponseMetadata", {}).get("HTTPStatusCode")
        return code in ("404", "NoSuchKey", "NotFound") or status == 404

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self._bucket_for(_check_key(key)), Key=key)
            return True
        except ClientError as e:
            if self._missing(e):
                return False
            raise

    def put(self, key: str, data: bytes, mime: str, *, checked: bool = False) -> bool:
        # `checked`: usage.store_blob just made the HEAD; one HEAD per new object, as the monthly counter assumes.
        # Two writers racing past the HEAD both PUT identical bytes and both count (over-count: conservative).
        if not checked and self.exists(key):
            return False
        self.client.put_object(
            Bucket=self._bucket_for(_check_key(key)), Key=key, Body=data, ContentType=mime, CacheControl=IMMUTABLE_CACHE,
        )
        return True

    def put_file(self, key: str, fh: BinaryIO, size: int, mime: str, *, checked: bool = False) -> bool:
        """One PutObject streamed from the file (botocore reads the body in chunks; one class A operation, as the
        monthly counter assumes; no multipart upload)."""
        if not checked and self.exists(key):
            return False
        fh.seek(0)
        self.client.put_object(
            Bucket=self._bucket_for(_check_key(key)), Key=key, Body=fh, ContentLength=size, ContentType=mime,
            CacheControl=IMMUTABLE_CACHE,
        )
        return True

    def delete_object_unsafe(self, key: str) -> None:
        """Deletes an object. ONLY for the R2 smoke check's own probe object (app.lms.files.smoke): content
        addressing means any other key may be shared, so orphan cleanup never deletes on r2 (delete() is a no-op)."""
        self.client.delete_object(Bucket=self._bucket_for(_check_key(key)), Key=key)

    def get(self, key: str) -> Optional[bytes]:
        from botocore.exceptions import ClientError

        try:
            res = self.client.get_object(Bucket=self._bucket_for(_check_key(key)), Key=key)
        except ClientError as e:
            if self._missing(e):
                return None
            raise
        return res["Body"].read()

    def public_url(self, key: str) -> Optional[str]:
        base = settings.R2_PUBLIC_BASE_URL.rstrip("/")
        if base and key.startswith("img/"):
            return f"{base}/{key}"
        return None

    def presigned_get(self, key: str, ttl: int, filename: str, content_type: Optional[str] = None,
                      attachment: bool = False) -> Optional[str]:
        safe = re.sub(r'[^A-Za-z0-9._-]', "_", filename or "image.webp")[:100] or "image.webp"
        params = {"Bucket": self._bucket_for(_check_key(key)), "Key": key,
                  "ResponseContentDisposition": f'{"attachment" if attachment else "inline"}; filename="{safe}"'}
        if content_type:
            params["ResponseContentType"] = content_type
        return self.client.generate_presigned_url("get_object", Params=params, ExpiresIn=ttl)


def build_storage(driver: str) -> BlobStorage:
    driver = (driver or "").lower()
    if driver == "local":
        return LocalBlobStorage()
    if driver == "db":
        return DbBlobStorage()
    if driver == "r2":
        return R2StorageService()
    raise RuntimeError(f"unknown LMS_STORAGE_DRIVER {driver!r}")


_lock = threading.Lock()
_singleton: Optional[tuple[tuple, BlobStorage]] = None


def _signature() -> tuple:
    d = settings.LMS_STORAGE_DRIVER.lower()
    return (d, _default_local_dir() if d == "local" else "")


def get_blob_storage() -> BlobStorage:
    """Process singleton built from settings (rebuilt if the driver/dir setting changes)."""
    global _singleton
    sig = _signature()
    cur = _singleton
    if cur is not None and cur[0] == sig:
        return cur[1]
    with _lock:
        if _singleton is None or _singleton[0] != sig:
            storage = build_storage(sig[0])
            if sig[0] == "local" and db_session.engine.dialect.name == "postgresql":
                logger.warning("LMS_STORAGE_DRIVER=local with PostgreSQL: files are lost on ephemeral disks")
            _singleton = (sig, storage)
        return _singleton[1]


def reset_blob_storage() -> None:
    global _singleton
    with _lock:
        _singleton = None


def media_url(sha256: str) -> str:
    """The ONLY place public image URLs are built (P2-2). Computed at read time, never stored."""
    base = settings.R2_PUBLIC_BASE_URL.rstrip("/")
    if settings.LMS_STORAGE_DRIVER.lower() == "r2" and base:
        return f"{base}/img/{sha256}.webp"
    return f"{settings.MEDIA_BASE_URL.rstrip('/')}/{sha256}.webp"
