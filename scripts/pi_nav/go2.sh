#!/bin/bash
# Go2 driver with a steady 5 s retry (compose service go2). It exits when the robot is off, busy or out of reach;
# Docker's own restarts back off to a minute. On stop, TERM lets it close its WebRTC session: the Go2 takes one
# client and would otherwise stay busy for a while.
driver=(/opt/go2_ws/install/go2_robot_sdk/lib/go2_robot_sdk/go2_driver_node --ros-args
        -r __node:=go2_driver_node --params-file /deictic/configs/robots/roxy_pi_nav.yaml)

trap 'kill -TERM "${pid}" 2>/dev/null; wait "${pid}"; exit 0' INT TERM
while true; do
    "${driver[@]}" & pid=$!
    wait "${pid}"
    sleep 5 & pid=$!
    wait "${pid}"
done
