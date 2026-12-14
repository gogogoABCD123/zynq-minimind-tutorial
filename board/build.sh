#!/bin/sh
set -eu
apt-get update -qq
apt-get install -y --no-install-recommends gcc-arm-none-eabi libnewlib-arm-none-eabi >/dev/null
arm-none-eabi-gcc -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -marm -O3 -fno-math-errno -ffunction-sections -fdata-sections -nostartfiles -T board/link.ld -Wl,--gc-sections,--wrap=malloc,--wrap=free board/main.c -lm -lc -lnosys -o build/board.elf
arm-none-eabi-objcopy -O binary build/board.elf build/board.bin
arm-none-eabi-size build/board.elf
