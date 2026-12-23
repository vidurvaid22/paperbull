FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 paperbull \
    && mkdir -p /app/data \
    && chown paperbull:paperbull /app/data
COPY backend/__init__.py backend/__init__.py
COPY backend/app backend/app
USER paperbull
EXPOSE 8001
CMD ["sh", "-c", "python -m backend.app.database && exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8001"]
