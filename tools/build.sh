#!/bin/bash
# Cross-compile the MiniMind2-Small C engine for Zynq-7020 (Cortex-A9, ARMv7-A).
# The same source also builds natively for host-side verification.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export PATH="$HOME/Applications/Docker.app/Contents/Resources/bin:$PATH"
DOCKER_BIN="$(command -v docker)"
export DOCKER_BIN

BUILD_ARGS=(-O2 -Wall -Wextra -Wno-unused-parameter)
SOURCES=(src/minimind.c src/main.c)

echo "== host build (x86-64, for reference checks) =="
"$DOCKER_BIN" run --rm --platform linux/amd64 \
  -v "$ROOT:/work" -w /work zynq-minimind-build \
  bash -lc "gcc ${BUILD_ARGS[*]} ${SOURCES[*]} -lm -o build/minimind_host"

echo "== ARM cross build (arm-linux-gnueabihf) =="
"$DOCKER_BIN" run --rm --platform linux/amd64 \
  -v "$ROOT:/work" -w /work zynq-minimind-build \
  bash -lc "arm-linux-gnueabihf-gcc -marm -march=armv7-a -mfpu=neon -mfloat-abi=hard \
            -O3 -ffast-math -fno-math-errno -Wall -Wextra -Wno-unused-parameter \
            -static ${SOURCES[*]} -lm -o build/minimind_arm"

echo "== logit dumper (host + ARM) =="
"$DOCKER_BIN" run --rm --platform linux/amd64 \
  -v "$ROOT:/work" -w /work zynq-minimind-build \
  bash -lc "gcc ${BUILD_ARGS[*]} src/minimind.c src/dump_logits.c -lm -o build/minimind_dump"

echo "== ARM hard-float build (Zynq-7000 OS) =="
"$DOCKER_BIN" run --rm --platform linux/amd64 \
  -v "$ROOT:/work" -w /work zynq-minimind-build \
  bash -lc "arm-linux-gnueabihf-gcc -marm -march=armv7-a -mfpu=neon -mfloat-abi=hard \
            -O3 -ffast-math -fno-math-errno -static \
            ${SOURCES[*]} -lm -o build/minimind_armhf"

"$DOCKER_BIN" run --rm --platform linux/amd64 \
  -v "$ROOT:/work" -w /work zynq-minimind-build \
  bash -lc "arm-linux-gnueabihf-gcc -marm -march=armv7-a -mfpu=neon -mfloat-abi=hard \
            -O3 -ffast-math -fno-math-errno -static \
            src/minimind.c src/dump_logits.c -lm -o build/minimind_dump_arm"

ls -lh build/
file build/minimind_host build/minimind_arm build/minimind_armhf build/minimind_dump build/minimind_dump_arm
