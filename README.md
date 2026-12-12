# mlops-dg

A small Flask app that takes an image and a prompt and returns a Gemini
generated description, packaged with Docker and deployed to Azure Web App
through GitHub Actions.

![Uploading a chart and getting a generated description](docs/screenshot.png)

I built the first version in August 2024 to learn the deployment path end to
end: containerize a model-backed app, push the image to Azure Container
Registry, and run it on Azure Web App. In December 2026 I came back to it and
fixed the things I would not ship today — most importantly a hardcoded API
key, which now comes from the environment — and added upload validation, a
health endpoint, request logging with request IDs, tests, and CI.

## How it works

```
browser ──▶ Flask (app.py) ──▶ Gemini (image + prompt)
                │
                ├─ validates the upload (image types, 10 MB limit)
                ├─ saves it under a generated filename
                └─ /health reports model + whether a key is configured
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY=your-key-here
python app.py
# open http://127.0.0.1:8000
```

Configuration is through environment variables; see `.env.example`.
Never commit a real key — `.env` is gitignored.

## Run with Docker

```bash
docker build -t mlops-dg .
docker run -p 8000:8000 -e GEMINI_API_KEY=your-key-here mlops-dg
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

The Gemini client is mocked in tests, so the suite runs without a key or
network access. CI runs the tests and a Docker build on every push.

## Deploy to Azure

Deployment is manual on purpose: run the
**Build and deploy container app to Azure Web App** workflow from the Actions
tab. It builds the image, pushes it to Azure Container Registry, and deploys
it to the Web App using the registry and publish-profile secrets stored in
GitHub. Set `GEMINI_API_KEY` in the Web App's application settings.

## Related

My newer production MLOps template — MLflow tracking, Helm, Terraform — is
[mlops-starter-kit](https://github.com/MAJAYKUMAR/mlops-starter-kit).
