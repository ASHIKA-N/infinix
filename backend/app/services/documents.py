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
        mime = file.content_type
        types = {
            "image/png": (".png",),
            "image/jpeg": (".jpeg", ".jpg"),
            "application/pdf": (".pdf",),
        }
        if (
            mime not in types
            or not name.lower().endswith(types[mime])
            or len(name) > 200
            or any(ord(c) < 32 for c in name)
        ):
            raise AppError("Use a PDF, JPEG or PNG with its original extension", 422)
        try:
            if mime == "application/pdf":
                if not data.startswith(b"%PDF-") or not data.rstrip().endswith(
                    b"%%EOF"
                ):
                    raise ValueError
                pdf = PdfReader(BytesIO(data), strict=True)
                if pdf.is_encrypted or not 1 <= len(pdf.pages) <= cfg.max_pdf_pages:
                    raise ValueError
                if any(
                    k in pdf.root_object
                    for k in ["/OpenAction", "/AA", "/AcroForm", "/Names"]
                ):
                    raise ValueError
                for page in pdf.pages:
                    if page.get("/AA") or page.get("/Annots"):
                        raise ValueError
            else:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", Image.DecompressionBombWarning)
                    with Image.open(BytesIO(data)) as img:
                        if (
                            img.format != ("JPEG" if mime == "image/jpeg" else "PNG")
                            or img.width * img.height > 16000000
                            or img.n_frames != 1
                        ):
                            raise ValueError
                        img.verify()
                    with Image.open(BytesIO(data)) as img:
                        img.load()
        except Exception:
            raise AppError(
                "Invalid image or PDF. Use a flat document without interactive content.",
                422,
            )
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
