FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# SQLite database lives here by default; mount a volume to persist it.
ENV DATABASE_URL=sqlite:///./task_management.db

EXPOSE 8000

# Set JWT_SECRET_KEY at run time, e.g.:
#   docker run -e JWT_SECRET_KEY=<long-random-secret> -p 8000:8000 task-management-api
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
