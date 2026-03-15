# Deploy F1 Race Room

## Option 1: Hugging Face Spaces (recommended, free)

1. **Create a Space**
   - Go to [huggingface.co/spaces](https://huggingface.co/spaces) and click **Create new Space**.
   - Name it (e.g. `f1-race-room`).
   - Choose **Gradio** as SDK.
   - Choose **Public**. Create the Space.

2. **Add your files**
   - In the Space, add these files (upload or clone repo and push):
     - `app.py` (entrypoint that launches the app; HF runs this by default)
     - `app_gradio.py`
     - `openf1_client.py`
     - `f1_ai.py`
     - `requirements.txt`

3. **Entrypoint**
   - The Space will run `app.py` by default. No need to change the App file in Settings.

4. **requirements.txt**
   - Your `requirements.txt` should contain:
   ```
   requests>=2.31.0
   gradio>=4.0.0
   ```
   - HF will install these and run the app. The app uses `PORT` set by HF and binds to `0.0.0.0`, so it will work in the Space.

5. **Build**
   - The Space will build and run. When it’s ready, you get a URL like `https://huggingface.co/spaces/<your-username>/<space-name>`.

**Notes**
- OpenF1 is called from the Space’s server, so no API keys are required.
- For heavy traffic, check HF’s rate limits and consider upgrading or another host.

---

## Option 2: Deploy with Docker

A `Dockerfile` is included. Build and run locally or push to any host that runs Docker (e.g. Railway, Render, Fly.io, your own server).

```bash
# Build
docker build -t f1-race-room .

# Run (maps container port 7860 to host 7860)
docker run -p 7860:7860 f1-race-room
```

Then open `http://localhost:7860`. To get a public URL, deploy the image to a cloud provider that supports Docker.

---

## Option 3: Railway / Render / Fly.io (no Docker)

- **Railway**: Connect your repo, set start command to `python app_gradio.py`, and add a `requirements.txt`. Railway sets `PORT`; the app uses it.
- **Render**: New Web Service → connect repo → Build: `pip install -r requirements.txt`, Start: `python app_gradio.py`. Set env var `PORT` if required (Render often injects it).
- **Fly.io**: Use the included Dockerfile and `fly launch` / `fly deploy`.

---

## Environment variables (optional)

| Variable       | Default | Description                          |
|----------------|---------|--------------------------------------|
| `PORT`         | `7860`  | Port the app listens on (set by HF, Railway, Render, etc.). |
| `GRADIO_SHARE` | `false` | Set to `true` for a temporary public link (local runs only). |
