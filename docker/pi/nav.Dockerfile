# syntax=docker/dockerfile:1
# Pi-only StreamVLN stack (docker/compose/pi-nav.yml): the Pi image plus the navigation node, its
# controller from the NaVILA fork, and an SSH client for the tunnel to the GPU server. Thin: builds in a minute.
#
# The base must contain the Go2 WebRTC driver (/opt/go2_ws). That version of docker/pi/Dockerfile is only in
# the Pi's ~/projects/deictic-collect so far; this repo's one has the camera alone.
#
# Build contexts: default = repo root, navila = $NAVILA_DIR (only navila_go2/common, pure Python)
ARG BASE=deictic/pi:humble
FROM ${BASE}

RUN test -x /opt/go2_ws/install/go2_robot_sdk/lib/go2_robot_sdk/go2_driver_node \
    || { echo "The base image has no Go2 driver: run 'make build-pi' in ~/projects/deictic-collect first" >&2; exit 1; }

RUN apt-get update && apt-get install -y --no-install-recommends openssh-client \
    && rm -rf /var/lib/apt/lists/*

COPY --from=navila navila_go2/__init__.py /opt/navila/navila_go2/__init__.py
COPY --from=navila navila_go2/common /opt/navila/navila_go2/common
ENV PYTHONPATH=/opt/navila

WORKDIR /nav_ws
COPY ros_ws/src/navila_node src/navila_node
RUN . /opt/go2_ws/install/setup.sh && colcon build && rm -rf build log
WORKDIR /
