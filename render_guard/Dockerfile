# Build on an ordinary amd64 CI machine. Pass an approved ubuntu:24.04@sha256:... .
# Use render_guard as the context. Never put customer data or credentials in a layer.
ARG BASE
FROM $BASE AS download
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl xz-utils
# Same Linux x64 archive hash pinned by the Apollo HTTPS runner. Verify both
# the reviewed pin and the upstream manifest before extracting anything.
RUN set -eu; \
    base=https://download.blender.org/release/Blender4.3; \
    file=blender-4.3.2-linux-x64.tar.xz; \
    expected=4da1c956673c0485e63054e563ee69198cc8f80d8157dd7592dffc8a6a5592e6; \
    curl --proto '=https' -fsS --max-time 60 "$base/blender-4.3.2.sha256" -o /tmp/manifest; \
    grep -Eq "^$expected[[:space:]]+\\*?$file\$" /tmp/manifest; \
    curl --proto '=https' -fsS --max-time 600 "$base/$file" -o /tmp/blender.tar.xz; \
    echo "$expected  /tmp/blender.tar.xz" | sha256sum -c -; \
    mkdir /opt/blender; tar -xJf /tmp/blender.tar.xz -C /opt/blender --strip-components=1
FROM $BASE
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 ca-certificates libgl1 libegl1 libx11-6 libxext6 libxi6 libxrender1 \
    libxfixes3 libxkbcommon0 libxrandr2 libxxf86vm1 libxcursor1 libxinerama1 \
    libsm6 libice6 libglib2.0-0t64 libgomp1 libdbus-1-3 libwayland-client0 libfontconfig1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=download /opt/blender /opt/blender
COPY apollo_worker.py /opt/job/apollo_worker.py
ENV PATH="/opt/blender:$PATH" NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics
RUN set -eu; ldd /opt/blender/blender >/tmp/deps; \
    if grep 'not found' /tmp/deps; then exit 1; fi; \
    blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
    --python-expr "import bpy,runpy,hashlib; runpy.run_path('/opt/job/apollo_worker.py'); (bpy.app.version==(4,3,2) and hasattr(hashlib,'file_digest') and 'cycles' in bpy.context.preferences.addons) or exit(1); print('BLENDER_RUNTIME_OK')"
WORKDIR /work
# The controller supplies an argv array. Default is a non-rendering smoke check.
ENTRYPOINT ["/opt/blender/blender","-b","--factory-startup","--disable-autoexec"]
CMD ["--python-exit-code","1","--python-expr","import bpy; print(bpy.app.version_string)"]
