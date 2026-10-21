import io

from test_mcp_api import call, data

from app.config import settings
from app.routers import documents
from app.url_files import RemoteFile


def test_url_import_copies_source_and_protects_export(client, sample_pdf, monkeypatch):
    monkeypatch.setattr(settings, "api_keys", {"alice": "alice-secret", "bob": "bob-secret"})
    auth = {"Authorization": "Bearer alice-secret"}
    streams = []

    async def fetch(url, filename, **kwargs):
        assert url == "https://oss.toolup.cn/file/old/input.pdf?signature=source"
        stream = io.BytesIO(sample_pdf.read_bytes())
        streams.append(stream)
        return RemoteFile(
            stream, filename or "input.pdf", "application/pdf", len(stream.getvalue())
        )

    monkeypatch.setattr(documents, "fetch_file", fetch)
    imported = data(
        call(
            client,
            "import_file_from_url",
            {
                "file_url": "https://oss.toolup.cn/file/old/input.pdf?signature=source",
            },
            auth,
        )
    )
    assert streams[0].closed
    assert imported["kind"] == "document"
    assert imported["page_count"] == 3
    result = data(
        call(
            client,
            "extract_pages",
            {
                "document_id": imported["id"],
                "page_numbers": [1],
                "filename": "result.pdf",
            },
            auth,
        )
    )
    artifact = result["files"][0]
    assert artifact["file_url"].startswith("http://")
    assert artifact["mime_type"] == "application/pdf"
    assert artifact["size_bytes"] > 0
    assert artifact["expires_at"]
    assert "alice-secret" not in artifact["file_url"]
    assert imported["file_id"] != artifact["file_id"]
    response = client.get(result["download_url"], headers=auth)
    assert response.status_code == 200 and response.content.startswith(b"%PDF-")
    assert client.get(result["download_url"]).status_code == 401
    assert (
        client.get(
            result["download_url"], headers={"Authorization": "Bearer bob-secret"}
        ).status_code
        == 404
    )


def test_rest_url_import_validates_pdf_and_cleans_up(client, monkeypatch):
    streams = []

    async def fetch(*args, **kwargs):
        stream = io.BytesIO(b"not a PDF")
        streams.append(stream)
        return RemoteFile(stream, "fake.pdf", "application/pdf", 9)

    monkeypatch.setattr(documents, "fetch_file", fetch)
    response = client.post(
        "/api/v1/files/import-url", json={"file_url": "https://cloud.example/fake.pdf"}
    )
    assert response.status_code == 422
    assert streams[0].closed
    assert not list((settings.data_dir / "originals").glob("*.pdf"))


def test_url_image_and_watermark_import(client, monkeypatch):
    from PIL import Image

    image = io.BytesIO()
    Image.new("RGB", (32, 24), "red").save(image, "PNG")
    body = image.getvalue()

    async def fetch(*args, **kwargs):
        return RemoteFile(io.BytesIO(body), "asset.png", "image/png", len(body))

    monkeypatch.setattr(documents, "fetch_file", fetch)
    for kind in ("image", "watermark"):
        imported = data(
            call(
                client,
                "import_file_from_url",
                {
                    "file_url": "https://cloud.example/asset.png",
                    "kind": kind,
                },
            )
        )
        assert imported["kind"] == kind
        assert imported["id"]
        endpoint = "images" if kind == "image" else "watermarks"
        assert client.get(f"/api/v1/{endpoint}/{imported['id']}/preview").status_code == 200


def test_asset_previews_use_file_service_and_deny_revoked_files(client, file_service):
    from PIL import Image

    image = io.BytesIO()
    Image.new("RGB", (10, 10), "blue").save(image, "PNG")
    for endpoint in ("images", "watermarks"):
        response = client.post(
            f"/api/v1/{endpoint}", files={"file": ("asset.png", image.getvalue(), "image/png")}
        )
        assert response.status_code == 201
        asset = response.json()
        preview = f"/api/v1/{endpoint}/{asset['id']}/preview"
        assert client.get(preview).content.startswith(b"\x89PNG")
        file_service.revoked.add(asset["file_id"])
        assert client.get(preview).status_code == 404
