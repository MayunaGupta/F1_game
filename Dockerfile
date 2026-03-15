# F1 Race Room — minimal deploy image
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app_gradio.py openf1_client.py f1_ai.py ./

ENV PORT=7860
EXPOSE 7860

CMD ["python", "app_gradio.py"]
