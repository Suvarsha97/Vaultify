# ClamAV for Vaultify in Azure Container Apps (runs next to the API, in the same replica).
# One change from the official image: new signatures are loaded without keeping two copies
# in memory, so ClamAV fits in about 1.5 GB instead of 3-4 GB (scans pause ~1 min on reload).
FROM clamav/clamav:stable
RUN set -e; f=/etc/clamav/clamd.conf; \
    sed -i '/^#\?[[:space:]]*ConcurrentDatabaseReload/d' "$f"; \
    echo 'ConcurrentDatabaseReload no' >> "$f"
