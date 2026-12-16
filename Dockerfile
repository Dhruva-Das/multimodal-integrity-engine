FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# the API's job runner calls run_integrity_check.py, and runs read reference_corpus/,
# so the project layout is kept as it is in the repo
COPY . .
RUN chmod +x server/entrypoint.sh

ENV SERVER_HOST=0.0.0.0 \
    HF_HUB_DISABLE_SYMLINKS_WARNING=1
EXPOSE 8080

WORKDIR /app/server
ENTRYPOINT ["./entrypoint.sh"]
