FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/starkstellar

RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY --chown=10001:10001 app/ app/
COPY --chown=10001:10001 backend/ backend/
COPY --chown=10001:10001 ml/v3/research_studio.py ml/v3/research_studio.py
RUN chown 10001:10001 /srv/starkstellar
USER 10001:10001
EXPOSE 8765
CMD ["python", "backend/serve.py", "--container"]
