import logging
import os
import time
import uuid

import google.generativeai as genai
from flask import Flask, g, jsonify, render_template, request, send_from_directory
from PIL import Image
from werkzeug.utils import secure_filename

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("mlops_dg")

app = Flask(__name__)

app.config["UPLOAD_FOLDER"] = os.environ.get("UPLOAD_FOLDER", "static/uploads")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB
app.config["GEN_MODEL_NAME"] = os.environ.get("GEN_MODEL_NAME", "gemini-1.5-flash")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}


@app.before_request
def start_request():
    g.request_id = uuid.uuid4().hex[:12]
    g.started_at = time.perf_counter()


@app.after_request
def log_request(response):
    elapsed_ms = (time.perf_counter() - g.started_at) * 1000
    response.headers["X-Request-ID"] = g.request_id
    logger.info(
        "request_id=%s method=%s path=%s status=%s latency_ms=%.1f",
        g.request_id, request.method, request.path,
        response.status_code, elapsed_ms,
    )
    return response

_model = None


def get_model():
    """Build the Gemini client on first use so the app can start (and be
    tested) without an API key. The key comes from the environment only."""
    global _model
    if _model is None:
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get(
            "GENERATIVE_API_KEY"
        )
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Copy .env.example to .env and "
                "add your key, or export it before starting the app."
            )
        genai.configure(api_key=api_key)
        _model = genai.GenerativeModel(app.config["GEN_MODEL_NAME"])
    return _model


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def generate_description(image_path, prompt):
    image = Image.open(image_path)
    response = get_model().generate_content([prompt, image])
    return response.text


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        file = request.files.get("file")
        prompt = request.form.get("prompt", "").strip()

        if file is None or file.filename == "":
            logger.info("request_id=%s upload_rejected reason=no_file", g.request_id)
            return render_template(
                "index.html", poem=None, image_filename=None,
                error="Choose an image to upload.",
            ), 400
        if not allowed_file(file.filename):
            logger.info("request_id=%s upload_rejected reason=bad_extension", g.request_id)
            return render_template(
                "index.html", poem=None, image_filename=None,
                error="Only image files are supported (png, jpg, gif, webp).",
            ), 400
        if not prompt:
            logger.info("request_id=%s upload_rejected reason=no_prompt", g.request_id)
            return render_template(
                "index.html", poem=None, image_filename=None,
                error="Enter a prompt for the image.",
            ), 400

        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
        file_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(file_path)

        started = time.perf_counter()
        try:
            result = generate_description(file_path, prompt)
        except RuntimeError as exc:
            logger.warning("request_id=%s generation_unavailable", g.request_id)
            return render_template(
                "index.html", poem=None, image_filename=None, error=str(exc)
            ), 503
        except Exception:
            logger.exception(
                "request_id=%s generation_failed latency_ms=%.1f",
                g.request_id, (time.perf_counter() - started) * 1000,
            )
            return render_template(
                "index.html", poem=None, image_filename=None,
                error="The model request failed. Please try again.",
            ), 502

        logger.info(
            "request_id=%s generation_ok model=%s latency_ms=%.1f",
            g.request_id, app.config["GEN_MODEL_NAME"],
            (time.perf_counter() - started) * 1000,
        )
        return render_template(
            "index.html", poem=result, image_filename=filename, error=None
        )

    return render_template("index.html", poem=None, image_filename=None, error=None)


@app.route("/health")
def health():
    return jsonify(
        status="ok",
        model=app.config["GEN_MODEL_NAME"],
        api_key_configured=bool(
            os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GENERATIVE_API_KEY")
        ),
    )


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(
        app.config["UPLOAD_FOLDER"], secure_filename(filename)
    )


@app.errorhandler(413)
def too_large(_error):
    return render_template(
        "index.html", poem=None, image_filename=None,
        error="Image is too large. The limit is 10 MB.",
    ), 413


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
