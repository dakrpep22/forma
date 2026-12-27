from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader

import app

EX = Path(__file__).parent / "examples"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "STORE", tmp_path)
    with TestClient(app.app) as c:
        yield c


def upload(name):
    return name, (EX / name).read_bytes()


def get_result(client, response):
    assert response.status_code == 201, response.text
    data = response.json()
    r = client.get(data["download_url"])
    assert r.status_code == 200 and len(r.content) == data["bytes"]
    assert "attachment" in r.headers["content-disposition"]
    return BytesIO(r.content)


@pytest.mark.parametrize("source,target", [
    ("chart.png", "jpeg"), ("chart.jpeg", "png"), ("chart.png", "webp")
])
def test_image(client, source, target):
    r = client.post("/api/convert", files={"file": upload(source)}, data={"format": target})
    with Image.open(get_result(client, r)) as im:
        im.load()
        assert im.format == target.upper() and im.size == (1440, 680)


def test_docx(client):
    r = client.post("/api/convert", files={"file": upload("orders.docx")}, data={"format": "pdf"})
    pages = PdfReader(get_result(client, r)).pages
    assert "Динамика заказов" in pages[0].extract_text()


def test_batch(client):
    files = [("files", upload(f)) for f in ("chart.png", "chart.jpeg")]
    r = client.post("/api/batch", files=files, data={"format": "webp"})
    with ZipFile(get_result(client, r)) as z:
        assert len(z.namelist()) == 2
        for name in z.namelist():
            assert Image.open(BytesIO(z.read(name))).format == "WEBP"


def test_merge(client):
    files = [("files", upload(f)) for f in ("orders.pdf", "chart.pdf")]
    pages = PdfReader(get_result(client, client.post("/api/merge", files=files))).pages
    assert len(pages) == 2
    assert "Динамика" in pages[0].extract_text()
    assert "полугодие" in pages[1].extract_text()


@pytest.mark.parametrize("file,target,status", [
    (upload("wrong.txt"), "png", 415), (("bad.png", b"xx"), "jpeg", 422),
    (("empty.png", b""), "jpeg", 422), (upload("orders.docx"), "png", 415),
    (("fake.jpeg", upload("chart.png")[1]), "png", 415)
])
def test_invalid(client, file, target, status):
    r = client.post("/api/convert", files={"file": file}, data={"format": target})
    assert r.status_code == status and r.json()["detail"]


def test_expiration(client, monkeypatch):
    r = client.post("/api/convert", files={"file": upload("chart.png")}, data={"format": "jpeg"})
    get_result(client, r)
    monkeypatch.setattr(app, "TTL", 0)
    assert client.get(r.json()["download_url"]).status_code == 404
    app.cleanup()
    assert not list(app.STORE.iterdir())


def test_limits(client, monkeypatch):
    monkeypatch.setattr(app, "LIMIT", 1)
    r = client.post("/api/convert", files={"file": upload("chart.png")}, data={"format": "jpeg"})
    assert r.status_code == 413
    assert client.get("/api/files/unknown").status_code == 404
