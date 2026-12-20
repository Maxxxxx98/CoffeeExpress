FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv/coffee
COPY requirements-docker.txt .
RUN python -m pip install --no-cache-dir --upgrade pip==26.3.1
RUN pip install --no-cache-dir -r requirements-docker.txt
COPY app.py check_stack.py database.py ./
COPY static/ ./static/
COPY templates/ ./templates/
USER 10001:10001
EXPOSE 8000
CMD ["sh", "-c", "python database.py && exec gunicorn --bind 0.0.0.0:${PORT:-8000} --workers 2 --access-logfile - app:app"]
