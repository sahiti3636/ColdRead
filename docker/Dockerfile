# Local Linux dev loop. PYTHON_VERSION must match Kaggle's minor version (brief 4.8).
ARG PYTHON_VERSION=3.13
FROM python:${PYTHON_VERSION}-slim-bookworm

ARG KSC_URL=https://github.com/kaitai-io/kaitai_struct_compiler/releases/download/0.11/kaitai-struct-compiler_0.11_all.deb
ARG KSC_SHA256=28d6b6ec917e394ed41cb6f62169a8f6b584d9a5242cbe0785b0568d95e032ea

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates default-jre-headless \
 && curl -fsSL -o /tmp/ksc.deb "$KSC_URL" \
 && echo "$KSC_SHA256  /tmp/ksc.deb" | sha256sum -c - \
 && (dpkg -i /tmp/ksc.deb || apt-get install -y -f) \
 && rm -rf /tmp/ksc.deb /var/lib/apt/lists/*

RUN pip install --no-cache-dir kaitaistruct==0.11 pytest==8.4.2 tokenizers==0.23.1
# Only for scripts/lora_metrics.py, which reads finished answers.
RUN pip install --no-cache-dir pyyaml==6.0.3
ENV PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/work/src
WORKDIR /work
