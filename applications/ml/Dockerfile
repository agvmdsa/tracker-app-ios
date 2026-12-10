FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MLFLOW_DISABLE_TELEMETRY=true DO_NOT_TRACK=1 MLFLOW_DISABLE_AGENT_HINT=1
WORKDIR /workspace/applications/ml
COPY applications/ml/requirements-linux.lock.txt .
RUN pip install --no-cache-dir -r requirements-linux.lock.txt
COPY applications/api/app /workspace/applications/api/app
COPY applications/ml/ml_demo ./ml_demo
COPY applications/ml/assets ./assets
COPY applications/ml/dashboard.html applications/ml/dashboard_d2.html ./
CMD ["uvicorn", "ml_demo.api:app", "--host", "0.0.0.0", "--port", "8000"]
