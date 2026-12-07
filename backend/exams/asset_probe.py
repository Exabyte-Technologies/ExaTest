"""Bounded child process for untrusted uploaded file inspection; emits JSON only."""

import json
import sys
import zipfile
from pathlib import Path


def need(condition, message):
    if not condition:
        raise ValueError(message)


def inspect_file(path, name, page_limit=500):
    """Validate content before serving previews. Office files are download-only."""
    suffix = Path(name).suffix.lower().lstrip(".")
    with open(path, "rb") as stream:
        header = stream.read(16)
    if suffix == "pdf":
        from pypdf import PdfReader

        need(header.startswith(b"%PDF-"), "The file is not a PDF.")
        try:
            reader = PdfReader(path, strict=True)
            need(
                not reader.is_encrypted and 0 < len(reader.pages) <= page_limit,
                f"Use an unencrypted PDF of at most {page_limit} pages.",
            )
        except ValueError:
            raise
        except Exception:
            raise ValueError("This PDF could not be read.")
        return {"mime": "application/pdf", "pages": len(reader.pages)}
    if suffix in ("png", "jpg", "jpeg", "webp"):
        from PIL import Image, UnidentifiedImageError

        try:
            with Image.open(path) as image:
                expected = {
                    "png": "PNG",
                    "jpg": "JPEG",
                    "jpeg": "JPEG",
                    "webp": "WEBP",
                }[suffix]
                need(
                    image.format == expected and image.width * image.height <= 25000000,
                    "Image content does not match its file type or is too large.",
                )
                image.verify()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            raise ValueError("This image could not be read.")
        return "image/jpeg" if suffix in ("jpg", "jpeg") else "image/" + suffix
    if suffix in ("txt", "csv"):
        try:
            with open(path, encoding="utf-8-sig") as stream:
                for line in stream:
                    need(
                        "\x00" not in line,
                        "Text files must not contain binary content.",
                    )
        except UnicodeError:
            raise ValueError("Use UTF-8 text or CSV files.")
        return "text/plain" if suffix == "txt" else "text/csv"
    if suffix in ("docx", "xlsx", "pptx"):
        required = {
            "docx": "word/document.xml",
            "xlsx": "xl/workbook.xml",
            "pptx": "ppt/presentation.xml",
        }[suffix]
        try:
            with zipfile.ZipFile(path) as archive:
                info = archive.infolist()
                names = archive.namelist()
                need(
                    len(info) <= 2000
                    and sum(i.file_size for i in info) <= 100 * 1024 * 1024,
                    "Office document expands beyond the allowed size.",
                )
                need(
                    "[Content_Types].xml" in names and required in names,
                    "Office content does not match its file type.",
                )
                need(
                    not any(
                        "vbaproject" in n.lower()
                        or n.startswith("/")
                        or ".." in Path(n).parts
                        for n in names
                    ),
                    "Macro-enabled or unsafe document content is not accepted.",
                )
                need(
                    not any(i.flag_bits & 1 for i in info),
                    "Encrypted documents are not accepted.",
                )
        except (zipfile.BadZipFile, OSError):
            raise ValueError("This Office document could not be read.")
        return (
            "application/vnd.openxmlformats-officedocument."
            + {
                "docx": "wordprocessingml.document",
                "xlsx": "spreadsheetml.sheet",
                "pptx": "presentationml.presentation",
            }[suffix]
        )
    raise ValueError("Unsupported file type.")


if __name__ == "__main__":
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
        # macOS does not implement a useful RLIMIT_AS; Linux workers enforce it.
        if sys.platform.startswith("linux"):
            resource.setrlimit(
                resource.RLIMIT_AS, (768 * 1024 * 1024, 768 * 1024 * 1024)
            )
        resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
        result = inspect_file(sys.argv[1], sys.argv[2], int(sys.argv[3]))
        print(json.dumps(result if isinstance(result, dict) else {"mime": result}))
    except Exception as error:
        print(
            json.dumps(
                {"error": str(error)[:300] or "The file could not be inspected."}
            )
        )
        sys.exit(1)
