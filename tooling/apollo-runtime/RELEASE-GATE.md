# Apollo render: qualify the actual launch image before paying for a GPU

The previous successful CPU check substituted Bash for the image entrypoint and did not retain the artifact. The later Vast job used a different stock image. Neither is a valid gate for another paid render.

## Produce and retain one tested image

1. Use a software-only build context: pinned amd64 base, official Blender 4.3.2 archive verified by SHA-256, and installed native dependencies. No scene, reference, job URL, API key, SSH key, or local credentials in the context or layers.
2. The image's own entrypoint must accept `--preflight` and `--render`. For preflight it invokes the same baked Blender binary as render mode and prints `APOLLO_IMAGE_HEADLESS_START_PASSED` only after an actual background Blender process starts and confirms its version. No GPU, job input or network access is required for this test.
3. Run `qualify-and-retain.sh BUILD_CONTEXT unique-tag:version NEW_OUTPUT_DIR`. It runs the **default** entrypoint without network or GPU, checks the marker, and saves the very same image plus its local config ID and artifact digest. It does not rent or publish. The older Dockerfile needs a real worker entrypoint before it can pass this newer gate.
4. Once an approved registry and access scope are set, load the saved archive and verify the config ID. Push **that loaded image** to the approved registry; do not rebuild from the same commit. Record the immutable **registry manifest digest**, which is different from both the local image config ID and the archive's gzip checksum.
5. On a clean runner, pull `registry/repository@sha256:<registry digest>`, verify Linux/amd64 and the same qualified local config ID, and repeat the same default-entrypoint CPU test with container networking disabled. No registry approved yet means no publish and no paid render. Registry credentials used for Vast should be short-lived and limited to pulling that image.

## Paid gate, one clip only

- Require the exact clean-pulled registry digest in Vast's `image` field. Use documented Entrypoint mode (`runtype: args`, `args: ["--render"]`); do not switch to the stock base or download Blender during boot. A rendered clip has not been verified until live OptiX initialization and all output checks pass.
- Only runtime input credentials: a short-lived GET for the exact archive and PUT for one MP4, plus a metadata-only status destination. No Drive mount, no project files in the image, and no VPS or storage with standing broad credentials.
- Quote one verified full RTX 4090 and storage/egress. Arm independent shutdown **before** the one create call. Match the original provider receipt to the exact rental and use an account inventory check to verify removal. Do not retry an ambiguous create. Stop immediately on terminal failure or success. No automatic batch expansion.
- Zero tolerance for CPU fallback, changed native settings, missing frames or wrong output: verify RTX 4090 OptiX, 120 frames at 24 fps, 1920x1080, 5.000 seconds, file digest, and clean decoded playback before delivery. Report GPU render time separately from startup and transfer.

Provider references: [Vast Create Instance](https://docs.vast.ai/api-reference/instances/create-instance), [Vast launch modes](https://docs.vast.ai/guides/instances/choosing/templates), [Docker digest pulls](https://docs.docker.com/reference/cli/docker/image/pull/).
