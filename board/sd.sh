#!/bin/bash
# Run in zynq-minimind-build at the repository root.
set -eu
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq uuid-dev bison flex libssl-dev libgnutls28-dev python3-setuptools python3-pyelftools swig bc device-tree-compiler gcc-arm-linux-gnueabihf >/dev/null
mkdir -p build/sd
tar xzf build/ub.tar.gz -C /tmp
root=$PWD
cd /tmp/u-boot-2024.01
export CROSS_COMPILE=arm-linux-gnueabihf-
cp "$root/board/zynq-mm.dts" arch/arm/dts/
mkdir -p board/xilinx/zynq/zynq-mm
cp "$root"/build/pl/mini/mini.gen/sources_1/bd/sys/ip/sys_ps_0/ps7_init_gpl.[ch] board/xilinx/zynq/zynq-mm/
make -s xilinx_zynq_virt_defconfig
cmd='fatload mmc 0:1 10000000 mini.bit && fpga loadb 0 10000000 ${filesize} && fatload mmc 0:1 2000000 model.bin && fatload mmc 0:1 100000 board.bin && fatload mmc 0:1 1000000 input.bin && dcache off && icache off && go 100000'
scripts/config --set-str DEFAULT_DEVICE_TREE zynq-mm --set-str OF_LIST zynq-mm --enable USE_BOOTCOMMAND --undefine BOOTCOMMAND --set-val BOOTDELAY -2 --disable SPL_OS_BOOT --disable ENV_IS_IN_SPI_FLASH --disable ENV_IS_IN_FAT --enable ENV_IS_NOWHERE --enable CMD_GO --enable CMD_CACHE
printf 'CONFIG_BOOTCOMMAND="%s"\n' "$cmd" >> .config
make -s olddefconfig
make -s -j4 DEVICE_TREE=zynq-mm
grep 'ps7_init_gpl.o' spl/u-boot-spl.map | head -1
grep '^CONFIG_BOOTCOMMAND=' .config
cp spl/boot.bin "$root/build/sd/BOOT.BIN"
cp u-boot.img "$root/build/sd/"
cd "$root"
cp build/pl/mini.bit build/model.bin build/board.bin build/sd/
python3 - <<'PY'
import json,struct
ids=json.load(open('board/verified-hello.json'))['input_ids']
open('build/sd/input.bin','wb').write(struct.pack('<252xIII%dI'%len(ids),1,len(ids),32,*ids))
PY
