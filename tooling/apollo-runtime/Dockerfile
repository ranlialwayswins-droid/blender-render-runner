FROM vastai/base-image@sha256:4b789215ada41b77fdf2ff4e95d0329b8afcd1fede8a23ed35691f64e1f71d22
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN set -euo pipefail; \
    export DEBIAN_FRONTEND=noninteractive; apt-get -qq update; \
    apt-get -qq install -y --no-install-recommends ca-certificates curl xz-utils \
      libx11-6 libxi6 libxfixes3 libxrender1 libxxf86vm1 libxext6 libsm6 libice6 libxkbcommon0 libgl1 libglx0 ffmpeg; \
    rm -rf /var/lib/apt/lists/*; \
    install -d -m 0755 /opt/apollo; cd /opt/apollo; \
    curl -fSs --retry 2 --connect-timeout 12 --max-time 150 https://download.blender.org/release/Blender4.3/blender-4.3.2-linux-x64.tar.xz -o blender.tar.xz; \
    echo '4da1c956673c0485e63054e563ee69198cc8f80d8157dd7592dffc8a6a5592e6  blender.tar.xz' | sha256sum -c -; \
    tar -xJf blender.tar.xz --no-same-owner; rm blender.tar.xz; \
    /opt/apollo/blender-4.3.2-linux-x64/blender --version
