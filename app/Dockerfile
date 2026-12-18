FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# One worker on purpose: /stats counters are per-process.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
