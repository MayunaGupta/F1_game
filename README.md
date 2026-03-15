# F1 — Live standings & bet on position in 5 laps

Single **Gradio** app using [OpenF1](https://openf1.org) data: live standings, qualifying (provisional pole + order), race control messages, and a simple bet (“driver will be in this position in 5 laps”).

## Run

```bash
cd F1
pip install -r requirements.txt
python app_gradio.py
```

Open the URL Gradio prints (default **http://127.0.0.1:7860**).

- Click **Refresh** to load session, standings, qualifying (if applicable), and race control.
- Choose a driver and position (1–20), then **Place bet**. Bets resolve automatically 5 laps later when you refresh.

## Files

- **`app_gradio.py`** — Gradio UI and logic (single entrypoint).
- **`openf1_client.py`** — OpenF1 API client (sessions, drivers, intervals, laps, race control, qualifying order).
- **`requirements.txt`** — `requests`, `gradio`.

## Deploy (optional)

To get a public URL (e.g. for friends), use [Hugging Face Spaces](https://huggingface.co/spaces) (free): create a new Space, choose **Gradio**, add `app_gradio.py` and `openf1_client.py`, set the Space’s main file to `app_gradio.py`, and add `requirements.txt`. The Space will run the app and give you a shareable link.
