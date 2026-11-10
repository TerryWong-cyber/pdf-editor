def test_delegated_pdf_storage_is_scoped(client, sample_pdf, monkeypatch):
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "internal-test")

    def headers(user):
        return {"Authorization": "Bearer internal-test", "X-User-ID": user}

    with sample_pdf.open("rb") as content:
        response = client.post(
            "/api/v1/documents",
            headers=headers("alice"),
            files=[("files", ("a.pdf", content, "application/pdf"))],
        )
    assert response.status_code == 201, response.text
    identifier = response.json()[0]["id"]
    assert (
        client.get("/api/v1/documents/" + identifier + "/pages/0/content", headers=headers("alice")).status_code == 200
    )
    assert client.get("/api/v1/documents/" + identifier + "/pages/0/content", headers=headers("bob")).status_code == 404
    assert client.get("/api/v1/documents/" + identifier + "/pages/0/content").status_code == 404
    assert (
        client.get("/api/v1/documents/" + identifier + "/pages/0/content", headers={"X-User-ID": "alice"}).status_code
        == 401
    )
