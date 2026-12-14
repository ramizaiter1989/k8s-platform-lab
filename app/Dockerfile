# Small, non-root image. Standard library only, so no pip install step.
FROM python:3.13-slim

# Apply Debian security fixes released after the base image was built
# (Trivy found fixable HIGH CVEs in glibc, OpenSSL and zstd in the lab).
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*

# The app is stdlib-only, so remove pip/setuptools/wheel and their vendored libraries.
# Trivy flagged fixable HIGH CVEs in them (lab finding); removing unused code beats patching it.
RUN pip uninstall -y pip setuptools wheel 2>/dev/null; \
    rm -rf /usr/local/lib/python3.13/site-packages/pip* /usr/local/lib/python3.13/site-packages/setuptools* \
           /usr/local/lib/python3.13/ensurepip /root/.cache

# Non-root user with a fixed UID so Kubernetes can enforce runAsNonRoot.
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin app

WORKDIR /app
COPY server.py .

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION}

USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/healthz',timeout=2).status==200 else 1)"
ENTRYPOINT ["python", "server.py"]
