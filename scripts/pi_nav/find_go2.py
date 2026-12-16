"""Finds the Go2 on this network: the hosts that answer on its WebRTC signalling port. `make nav-find-go2`"""

import asyncio
import ipaddress
import json
import subprocess

PORT = 9991  # con_notify, the first request of the WebRTC handshake (go2_ros2_sdk, http_client.py)


async def check(ip):
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(str(ip), PORT), 1.5)
        w.close()
        return str(ip)
    except (OSError, asyncio.TimeoutError):
        return None


async def main():
    nets = set()
    for link in json.loads(subprocess.check_output(["ip", "-j", "-4", "addr"])):
        if link["ifname"].startswith(("wl", "eth", "en")):
            for a in link["addr_info"]:
                net = ipaddress.ip_interface(f"{a['local']}/{a['prefixlen']}").network
                nets.add(net if net.prefixlen >= 22 else ipaddress.ip_network(f"{a['local']}/24", strict=False))
    print("looking on", ", ".join(map(str, nets)) or "no network")
    found = [ip for ip in await asyncio.gather(*(check(ip) for n in nets for ip in n.hosts())) if ip]
    print("\n".join(f"Go2 at {ip}: put GO2_IP={ip} in .env" for ip in found)
          or "no Go2 found: is it on, and on this Wi-Fi?")


asyncio.run(main())
