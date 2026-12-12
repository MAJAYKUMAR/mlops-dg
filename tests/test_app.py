import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app as app_module
from PIL import Image


def png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (2, 2), color="red").save(buf, format="PNG")
    buf.seek(0)
    return buf


def make_client(tmp_path):
    app_module.app.config["TESTING"] = True
    app_module.app.config["UPLOAD_FOLDER"] = str(tmp_path)
    return app_module.app.test_client()


def test_health_reports_model_and_key_state(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GENERATIVE_API_KEY", raising=False)
    client = make_client(tmp_path)

    response = client.get("/health")

    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["api_key_configured"] is False


def test_index_loads(tmp_path):
    client = make_client(tmp_path)
    assert client.get("/").status_code == 200


def test_rejects_non_image_upload(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/",
        data={
            "file": (io.BytesIO(b"not an image"), "notes.txt"),
            "prompt": "describe this",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert b"Only image files" in response.data


def test_rejects_missing_prompt(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/",
        data={"file": (io.BytesIO(b"fake"), "photo.png"), "prompt": "  "},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert b"Enter a prompt" in response.data


def test_upload_generates_description(tmp_path, monkeypatch):
    monkeypatch.setattr(
        app_module,
        "generate_description",
        lambda path, prompt: f"a description for: {prompt}",
    )
    client = make_client(tmp_path)

    response = client.post(
        "/",
        data={
            "file": (png_bytes(), "photo.png"),
            "prompt": "what is in this image?",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert b"a description for: what is in this image?" in response.data
    # Saved under a generated name, not the raw client filename.
    saved = os.listdir(tmp_path)
    assert len(saved) == 1
    assert saved[0].endswith("_photo.png")


def test_missing_api_key_is_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GENERATIVE_API_KEY", raising=False)
    monkeypatch.setattr(app_module, "_model", None)
    client = make_client(tmp_path)

    response = client.post(
        "/",
        data={
            "file": (png_bytes(), "photo.png"),
            "prompt": "describe",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 503
    assert b"GEMINI_API_KEY is not set" in response.data


def test_request_id_header_is_set_and_unique(tmp_path):
    client = make_client(tmp_path)
    first = client.get("/health")
    second = client.get("/health")
    assert first.headers["X-Request-ID"]
    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]
