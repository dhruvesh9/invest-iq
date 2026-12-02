FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml ./
COPY app ./app
COPY scripts ./scripts
COPY data ./data
COPY evaluation ./evaluation
RUN pip install --no-cache-dir .
ENV DATABASE_PATH=/app/.local/mvp.sqlite3
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
