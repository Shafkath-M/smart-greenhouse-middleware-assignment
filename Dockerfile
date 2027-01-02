FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pytest.ini .
COPY node/ node/
COPY client/ client/
COPY tests/ tests/

CMD ["uvicorn", "node.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]