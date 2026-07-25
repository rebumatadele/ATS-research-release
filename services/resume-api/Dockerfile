FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py portal_api.py zpdf_wrapper.py auth.py monitoring.py analytics.py ./

EXPOSE 8300

CMD ["uvicorn", "portal_api:app", "--host", "0.0.0.0", "--port", "8300"]
