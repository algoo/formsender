FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    FLASK_APP=formsender:create_app

WORKDIR /app

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

COPY docker/supervisord.conf docker/supervisord-dev.conf docker/entrypoint.sh /opt/formsender/docker/
RUN chmod +x /opt/formsender/docker/entrypoint.sh \
    && mkdir -p /var/log/formsender /static /config

EXPOSE 8000

ENTRYPOINT ["/opt/formsender/docker/entrypoint.sh"]
