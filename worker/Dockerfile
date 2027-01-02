FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py ./app.py
COPY spotify_ingestion.py ./spotify_ingestion.py
COPY spotify_rate_gate.py ./spotify_rate_gate.py
COPY file_import.py ./file_import.py
COPY recaps.py ./recaps.py
COPY musicbrainz.py ./musicbrainz.py

RUN addgroup --system appuser \
    && adduser --system --ingroup appuser appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8001

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8001"]
