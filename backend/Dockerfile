FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# All pinned dependencies ship wheels for this platform, so no compiler is needed.
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --system --uid 10001 --home-dir /app app
COPY --chown=app:app . .
# Pre-create writable directories so new named volumes inherit this ownership.
RUN mkdir -p /app/uploads /app/mail_sink && chown app:app /app/uploads /app/mail_sink

USER app
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
