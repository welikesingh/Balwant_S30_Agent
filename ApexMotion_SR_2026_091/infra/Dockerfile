FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && groupadd --system appgroup && useradd --system --gid appgroup appuser
COPY --chown=appuser:appgroup backend backend
COPY --chown=appuser:appgroup agents agents
COPY --chown=appuser:appgroup data data
RUN mkdir /app/runtime && chown appuser:appgroup /app/runtime
USER appuser
EXPOSE 8000
CMD ["uvicorn","backend.api.main:app","--host","0.0.0.0","--port","8000"]
