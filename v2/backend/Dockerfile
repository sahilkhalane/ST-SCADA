FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=65534:65534 . .
USER 65534:65534
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8101","--no-access-log"]
