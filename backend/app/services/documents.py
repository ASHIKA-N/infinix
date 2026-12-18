import warnings
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image
from pypdf import PdfReader
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.benefits import Document


@event.listens_for(Session, "after_rollback")
def rollback(db):
    for path in db.info.pop("new_files", []):
        path.unlink(missing_ok=True)


@event.listens_for(Session, "after_commit")
def committed(db):
    db.info.pop("new_files", None)


# Other formats are private downloads only. Never render browser-provided MIME types.
IMAGE_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "GIF": "image/gif",
    "TIFF": "image/tiff",
    "BMP": "image/bmp",
    "AVIF": "image/avif",
    "ICO": "image/x-icon",
    "JPEG2000": "image/jp2",
}


def proof_type(name, data):
    suffix = Path(name).suffix.lower()
    if suffix in {
        ".exe",
        ".com",
        ".msi",
        ".bat",
        ".cmd",
        ".ps1",
        ".scr",
        ".sh",
        ".js",
        ".vbs",
        ".lnk",
        ".hta",
        ".dll",
        ".apk",
        ".jar",
        ".html",
        ".htm",
    } or data.startswith((b"MZ", b"\x7fELF", b"#!")):
        raise AppError("Executable files and scripts cannot be used as proof.", 422)
    if suffix == ".pdf" or data.startswith(b"%PDF-"):
        try:
            if not data.startswith(b"%PDF-"):
                raise ValueError
            pdf = PdfReader(BytesIO(data), strict=False)
            if pdf.is_encrypted or not pdf.pages:
                raise ValueError
            for obj in (pdf.root_object, *pdf.pages):
                if obj.get("/AA"):
                    raise ValueError
                action = obj.get("/OpenAction")
                if (
                    action
                    and isinstance(action.get_object(), dict)
                    and action.get_object().get("/S") != "/GoTo"
                ):
                    raise ValueError
            names = pdf.root_object.get("/Names")
            if names and any(
                k in names.get_object() for k in ("/JavaScript", "/EmbeddedFiles")
            ):
                raise ValueError
        except Exception:
            raise AppError(
                "Choose a readable PDF with at least one page, without passwords, scripts or embedded files.",
                422,
            )
        return "application/pdf"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=list(IMAGE_TYPES)) as img:
                if img.width * img.height > 50000000:
                    raise ValueError
                mime = IMAGE_TYPES[img.format]
                img.load()
                return mime
    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        if suffix in {
            ".jpg",
            ".jpeg",
            ".jfif",
            ".png",
            ".webp",
            ".gif",
            ".tif",
            ".tiff",
            ".bmp",
            ".avif",
            ".ico",
            ".jp2",
        }:
            raise AppError(
                "The image is damaged or exceeds 50 megapixels. Try exporting it again.",
                422,
            )
    return "application/octet-stream"


class PrivateStorage:
    def path(self, key):
        root = Path(get_settings().document_storage_path).resolve()
        dest = (root / key).resolve()
        if dest.parent != root:
            raise AppError("Invalid attachment", 400)
        return dest

    def store(self, db, file):
        cfg = get_settings()
        maximum = cfg.max_document_size_mb * 1024**2
        data = file.file.read(maximum + 1)
        if len(data) > maximum:
            raise AppError(f"Maximum {cfg.max_document_size_mb} MB per document", 413)
        name = Path(file.filename.replace(chr(92), "/")).name
        if not data or not name or len(name) > 200 or any(ord(c) < 32 for c in name):
            raise AppError("Choose a non-empty file with a valid filename.", 422)
        mime = proof_type(name, data)
        key = uuid4().hex
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with path.open("xb") as f:
            db.info.setdefault("new_files", []).append(path)
            f.write(data)
        return Document(
            filename=name,
            storage_key=key,
            size=len(data),
            mime=mime,
            digest=sha256(data).hexdigest(),
        )


storage = PrivateStorage()
