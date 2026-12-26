# The monitor as a service: no models and no text of the answers on disk.
FROM python:3.13-slim
WORKDIR /app
RUN useradd --create-home watch && mkdir /data && chown watch /data
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY data_spec ./data_spec
COPY results/monitor.json results/tables.npz ./results/
RUN pip install --no-cache-dir -e ".[serve]"
USER watch
ENV ASSISTWATCH_MONITOR=/app/results/monitor.json ASSISTWATCH_DB=/data/monitor.db
VOLUME /data
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request as u, os; u.urlopen(u.Request('http://127.0.0.1:8000/status', headers={'Authorization': 'Bearer ' + os.environ.get('ASSISTWATCH_TOKEN', '')}))"
CMD ["uvicorn", "--factory", "assistwatch.service:from_environment", "--host", "0.0.0.0", "--port", "8000"]
