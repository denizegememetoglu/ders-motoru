# ders-motoru — one image: serve (stdlib-only) + build pipeline + review.
#
#   scripts/fetch_vendor.sh              # vendor/ is not in git — fetch FIRST
#   docker build -f docker/Dockerfile -t ders-motoru .
#
# The server binds 127.0.0.1 and nothing else, in or out of a container —
# compose runs with network_mode: host so that stays literally true.
FROM python:3.12-slim

# node runs the vendored bundles: ts-fsrs for `ders review`, pyodide for
# build-time code verification. Same files the browser loads.
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# Build-time pipeline dependencies (kept in sync with pyproject.toml).
# Study-time commands never import any of these.
RUN pip install --no-cache-dir \
    "pymupdf>=1.24" "pillow>=10.0" "openpyxl>=3.1" "matplotlib>=3.8"

WORKDIR /app
COPY ders ./ders
COPY engine/ engine/
COPY store/ store/
COPY server/ server/
COPY cli/ cli/
COPY pipeline/ pipeline/
COPY scripts/ scripts/

# Courses and the SQLite store live OUTSIDE the image (compose volumes):
# course content may derive from confidential sources and never ships.
VOLUME ["/app/courses", "/app/data"]

EXPOSE 8642
ENTRYPOINT ["./ders"]
CMD ["serve", "--port", "8642"]
