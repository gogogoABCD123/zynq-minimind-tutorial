FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates locales sudo curl git python3 python3-pip \
    build-essential gcc-multilib g++ make graphviz unzip \
    libgl1-mesa-dri libgl1 libgtk2.0-0 libgtk-3-0 libnss3 \
    libjpeg-turbo8 libtinfo5 libncursesw5 libudev1 libselinux1 zlib1g \
    libx11-6 libxext6 libxrender1 libxtst6 libxi6 \
    dbus-x11 xauth x11-utils xterm lxterminal lxde-core \
    tigervnc-standalone-server tigervnc-tools fonts-dejavu-core && \
    sed -i '/^# en_US.UTF-8 UTF-8/s/^# //' /etc/locale.gen && \
    locale-gen && apt-get clean && rm -rf /var/lib/apt/lists/*

ENV LANG=en_US.UTF-8
RUN useradd -m -s /bin/bash user && mkdir -p /opt/Xilinx && \
    chown user:user /opt/Xilinx
USER user
WORKDIR /home/user
