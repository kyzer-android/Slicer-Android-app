# ElegooSlicer exige la glibc 2.38 ou plus récente : Ubuntu 24.04 minimum.
FROM ubuntu:24.04 AS slicer
ARG ELEGOO_VERSION=1.5.3.5
ARG ELEGOO_SHA256=7b3b3f08e0d0d51bb472c85865d1be9b0c28385423daba1cb0c3b225d0101afc
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /tmp
RUN curl -fsSL --retry 3 -o slicer.AppImage \
        "https://github.com/ELEGOO-3D/ElegooSlicer/releases/download/v${ELEGOO_VERSION}/ElegooSlicer_Linux_V${ELEGOO_VERSION}.AppImage" \
    && echo "${ELEGOO_SHA256}  slicer.AppImage" | sha256sum -c - \
    && chmod +x slicer.AppImage \
    && ./slicer.AppImage --appimage-extract > /dev/null \
    && mv squashfs-root /opt/elegoo-slicer \
    && chmod -R a+rX /opt/elegoo-slicer

FROM ubuntu:24.04
# Bibliothèques attendues par le slicer (liste établie par nict41/nict41-s-HA-Apps).
# Xvfb fournit l'écran virtuel dont il a besoin, même en ligne de commande.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates fonts-dejavu-core python3 python3-venv tini xauth xvfb \
        libatk1.0-0t64 libcairo-gobject2 libcairo2 libdbus-1-3 libegl1 libfontconfig1 \
        libgdk-pixbuf-2.0-0 libgl1 libgl1-mesa-dri libglib2.0-0t64 libglu1-mesa libglx0 \
        libgstreamer-plugins-base1.0-0 libgstreamer1.0-0 libgtk-3-0t64 libharfbuzz0b libice6 \
        libjavascriptcoregtk-4.1-0 libopengl0 libpango-1.0-0 libpangocairo-1.0-0 \
        libpangoft2-1.0-0 libsecret-1-0 libsm6 libsoup-3.0-0 libwayland-client0 \
        libwayland-egl1 libwayland-server0 libwebkit2gtk-4.1-0 libx11-6 libxext6 libxkbcommon0 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=slicer /opt/elegoo-slicer /opt/elegoo-slicer
# Une bibliothèque manquante fait échouer la construction, pas le premier tranchage.
RUN missing="$(LD_LIBRARY_PATH=/opt/elegoo-slicer/lib/orca-runtime:/opt/elegoo-slicer/bin \
        ldd /opt/elegoo-slicer/bin/elegoo-slicer | grep 'not found' || true)" \
    && if [ -n "${missing}" ]; then echo "${missing}"; exit 1; fi

COPY requirements.txt /srv/
RUN python3 -m venv /srv/venv && /srv/venv/bin/pip install --no-cache-dir -r /srv/requirements.txt
COPY app /srv/app

RUN useradd --uid 10001 --create-home slicer && install -d -o slicer -g slicer /data
USER slicer
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD \
    ["/srv/venv/bin/python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=4)"]
ENTRYPOINT ["tini", "--", "/srv/venv/bin/python", "-m", "app.main"]
