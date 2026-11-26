# Vaultify API image. Built from the REPO ROOT (see docker-compose.yml), because the
# API also needs the policy pages and the gold set from the data folder.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv/backend

# 1. Packages first: this slow layer is cached until requirements.txt changes.
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

# 2. The code and the data the API reads at run time.
COPY backend/ /srv/backend/
COPY data/policy_kb/ /srv/data/policy_kb/
COPY data/gold/ /srv/data/gold/
COPY data/help_center/ /srv/data/help_center/
# The policy search index built on your computer (python -m app.ai.build_index).
COPY data/indexes/ /srv/data/indexes/

# 3. Run as an ordinary user, not root.
RUN useradd --create-home vaultify \
    && mkdir -p /srv/data/uploads \
    && chown -R vaultify:vaultify /srv
USER vaultify

EXPOSE 8000
# Load the demo data only on the very first start, then serve the API.
# --proxy-headers: behind a load balancer the client's real IP comes from X-Forwarded-For,
# so rate limits and security logs see each person, not the proxy.
CMD ["sh", "-c", "python -m app.db.seed --if-empty && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*'"]