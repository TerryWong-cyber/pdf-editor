from unittest.mock import AsyncMock

from app.file_service_client import FileServiceClient, FileServiceError

ARTIFACT = {
    "file_id": "00000000-0000-0000-0000-000000000010",
    "file_url": "https://files.example/content?token=short",
    "filename": "result.pdf",
    "mime_type": "application/pdf",
    "size_bytes": 10,
    "sha256": "hash",
    "expires_at": "2099-01-01T00:00:00Z",
}


def test_original_and_export_publish_central_refs(client, sample_pdf, file_service):
    with sample_pdf.open("rb") as stream:
        original = client.post(
            "/api/v1/documents", files={"files": ("source.pdf", stream, "application/pdf")}
        ).json()[0]
    response = client.post(
        "/api/v1/exports",
        json={
            "filename": "result.pdf",
            "pages": [{"kind": "source", "document_id": original["id"], "page_index": 0}],
        },
    )
    assert response.status_code == 201
    result = response.json()
    output_id = result["files"][0]["file_id"]
    assert output_id != original["file_id"] and len(file_service.calls) == 2
    path = result["download_url"]
    assert client.get(path).content == file_service.contents[output_id]
    assert client.get(path + "&proxy=true").content.startswith(b"%PDF-")
    file_service.revoked.add(output_id)
    assert client.get(path).status_code == 404
    assert client.get(path + "&proxy=true").status_code == 404


def test_central_failure_is_not_local_upload_success(client, sample_pdf, monkeypatch):
    monkeypatch.setenv("FILE_SERVICE_BASE_URL", "https://files.example")
    monkeypatch.setattr(
        FileServiceClient,
        "publish",
        AsyncMock(side_effect=FileServiceError(503, "file_service_not_configured")),
    )
    with sample_pdf.open("rb") as stream:
        result = client.post(
            "/api/v1/documents", files={"files": ("source.pdf", stream, "application/pdf")}
        )
    assert result.status_code == 503
