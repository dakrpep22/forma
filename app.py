import asyncio
import logging
import os
import shutil
import subprocess
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from uuid import uuid4
from zipfile import ZipFile

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter

BASE = Path(__file__).resolve().parent
STORE = BASE / ".results"
TTL = max(1, int(os.getenv("TTL_SECONDS", "3600")))
LIMIT = 25 * 1024**2
IMAGES = {"png", "jpeg", "webp"}
SLOTS = BoundedSemaphore(2)


def cleanup():
    for path in STORE.glob("*/*"):
        with suppress(OSError):
            if time.time() - path.stat().st_mtime >= TTL:
                path.unlink()
                path.parent.rmdir()


async def sweep():
    while True:
        await asyncio.to_thread(cleanup)
        await asyncio.sleep(min(60, TTL))


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(sweep())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Forma • Конвертер файлов", version="1.0", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    return JSONResponse({"detail": "Проверьте поля формы в /docs. Укажите файл и нужный формат или список файлов для объединения."}, 422)


@app.middleware("http")
async def size_limit(request: Request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdigit():
            return JSONResponse({"detail": "Передайте Content-Length."}, 411)
        if int(size) > LIMIT + 65536:
            return JSONResponse({"detail": "Запрос превышает лимит 25 МБ."}, 413)
    return await call_next(request)


def check(condition, message, status=422):
    if not condition:
        raise HTTPException(status, message)


def office():
    return shutil.which("soffice") or shutil.which(r"C:\Program Files\LibreOffice\program\soffice.exe")


def document(source, dest):
    with ZipFile(source) as archive:
        check("word/document.xml" in archive.namelist() and "[Content_Types].xml" in archive.namelist(),
              "Неверная структура DOCX.")
        check(sum(item.file_size for item in archive.infolist()) <= 100 * 1024**2,
              "Распакованный DOCX превышает 100 МБ.", 413)
        check(not any(n.lower().endswith("vbaproject.bin") for n in archive.namelist()),
              "Документы с макросами не поддерживаются.", 415)
    binary = office()
    check(binary, "Для DOCX установите LibreOffice на сервере.", 503)
    profile = (source.parent / "profile").as_uri()
    subprocess.run([binary, "-env:UserInstallation=" + profile, "--headless", "--norestore",
                    "--convert-to", "pdf", "--outdir", str(dest.parent), str(source)],
                   timeout=60, check=True, capture_output=True)
    check(dest.exists() and len(PdfReader(dest).pages), "Не удалось создать PDF.")


def picture(source, dest, kind, target):
    with Image.open(source, formats=["PNG", "JPEG", "WEBP"]) as img:
        check(img.format.lower() == kind, "Содержимое не совпадает с расширением.", 415)
        check(img.width * img.height <= 24000000, "Изображение больше 24 Мп.", 413)
        check(not getattr(img, "is_animated", False), "Анимация не поддерживается.", 415)
        rgba = ImageOps.exif_transpose(img).convert("RGBA")
        if target == "jpeg":
            output = Image.new("RGB", rgba.size, "white")
            output.paste(rgba, mask=rgba.getchannel("A"))
        else:
            output = rgba
        output.save(dest, quality=92)


def publish(path):
    key = uuid4().hex
    folder = STORE / key
    folder.mkdir(parents=True)
    size = path.stat().st_size
    shutil.move(path, folder / path.name)
    (folder / path.name).touch()
    return dict(id=key, filename=path.name, bytes=size, expires_in=TTL,
                download_url="/api/files/" + key)


def process(files, target, merge=False):
    check(1 <= len(files) <= 10, "Выберите от 1 до 10 файлов.", 400)
    check(not merge or len(files) >= 2, "Для объединения нужны минимум два PDF.", 400)
    check(sum(f.size or 0 for f in files) <= LIMIT, "Общий размер превышает 25 МБ.", 413)
    check(SLOTS.acquire(False), "Сервер занят. Повторите запрос позже.", 429)
    try:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            outputs = []
            if merge:
                writer = PdfWriter()
            target = normalize(target)
            for i, upload in enumerate(files, 1):
                kind = normalize(Path(upload.filename or "").suffix[1:])
                check(upload.size, f"Файл №{i} пуст.")
                if merge:
                    check(kind == "pdf", "Для объединения подходят только PDF.", 415)
                    reader = PdfReader(upload.file)
                    check(not reader.is_encrypted, "Снимите пароль с PDF.")
                    check(len(reader.pages), "В PDF нет страниц.")
                    writer.append(reader)
                    continue
                check((kind == "docx" and target == "pdf") or
                      (kind in IMAGES and target in IMAGES and kind != target),
                      f"Файл №{i}. Доступны DOCX → PDF и смена формата между PNG, JPEG и WebP.", 415)
                source = root / f"forma-{i:02}.{kind}"
                dest = source.with_suffix("." + target)
                with source.open("wb") as stream:
                    shutil.copyfileobj(upload.file, stream)
                if kind == "docx":
                    document(source, dest)
                else:
                    picture(source, dest, kind, target)
                outputs.append(dest)
            if merge:
                result = root / "merged.pdf"
                writer.write(str(result))
            elif len(outputs) > 1:
                result = root / "forma.zip"
                with ZipFile(result, "w") as archive:
                    for path in outputs:
                        archive.write(path, path.name)
            else:
                result = outputs[0]
            return publish(result)
    except HTTPException:
        raise
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "LibreOffice не успел обработать документ за 60 секунд.")
    except Exception:
        logging.exception("Conversion failed")
        raise HTTPException(422, "Не удалось прочитать файл. Проверьте формат и целостность данных.")
    finally:
        SLOTS.release()


def normalize(value):
    value = value.strip().lower()
    return "jpeg" if value == "jpg" else value


@app.post("/api/convert", status_code=201, summary="Преобразовать один файл")
def convert(file: UploadFile, format: str = Form(...)):
    return process([file], format)


@app.post("/api/batch", status_code=201, summary="Преобразовать несколько файлов в один формат")
def batch(files: list[UploadFile], format: str = Form(...)):
    check(len(files) >= 2, "Для пакета нужны минимум два файла.", 400)
    return process(files, format)


@app.post("/api/merge", status_code=201, summary="Объединить PDF по порядку")
def merge(files: list[UploadFile]):
    return process(files, "pdf", True)


@app.get("/api/files/{key}", response_class=FileResponse, summary="Скачать результат")
def download(key: str):
    if len(key) == 32 and all(c in "0123456789abcdef" for c in key):
        with suppress(OSError):
            for path in (STORE / key).glob("*"):
                if time.time() - path.stat().st_mtime < TTL:
                    return FileResponse(path, filename=path.name, headers={"Cache-Control": "no-store"})
    raise HTTPException(404, "Файл не найден или срок хранения истёк.")


@app.get("/api/health")
def health():
    return {"status": "ok", "libreoffice": bool(office()), "ttl": TTL}


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(BASE / "index.html")
