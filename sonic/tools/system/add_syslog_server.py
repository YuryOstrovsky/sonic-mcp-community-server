"""Tool: add_syslog_server

Add a remote syslog server to a SONiC switch.

Risk: MUTATION, requires_confirmation=true.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Any, Dict

from sonic.tools._common import require_switch_ip


_VALID_SEVERITIES = {
    "emerg", "alert", "crit", "error",
    "warning", "notice", "info", "debug",
}
_VALID_PROTOCOLS = {"udp", "tcp"}
_VRF_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def _read_syslog(transport, switch_ip: str) -> str:
    res = transport.ssh.run(
        switch_ip,
        "sh -c 'show syslog'",
    )
    if res.exit_status != 0:
        raise RuntimeError(
            f"show syslog failed ({res.exit_status}): {res.stderr[:300]}"
        )
    return res.stdout


def add_syslog_server(
    *,
    inputs: Dict[str, Any],
    registry,
    transport,
    context: Dict[str, Any],
) -> Dict[str, Any]:
    switch_ip = require_switch_ip(inputs, context)

    try:
        server_ip = str(ipaddress.ip_address(
            str(inputs.get("server_ip", "")).strip()
        ))
    except ValueError:
        raise ValueError("server_ip must be a valid IPv4 or IPv6 address")

    try:
        port = int(inputs.get("port", 514))
    except (TypeError, ValueError):
        raise ValueError("port must be an integer")

    if not 1 <= port <= 65535:
        raise ValueError("port must be between 1 and 65535")

    vrf = str(inputs.get("vrf", "mgmt")).strip()
    if not _VRF_RE.fullmatch(vrf):
        raise ValueError("vrf contains invalid characters")

    protocol = str(inputs.get("protocol", "udp")).lower().strip()
    if protocol not in _VALID_PROTOCOLS:
        raise ValueError("protocol must be udp or tcp")

    severity = str(inputs.get("severity", "info")).lower().strip()
    if severity not in _VALID_SEVERITIES:
        raise ValueError(
            "invalid severity; allowed: " + ", ".join(sorted(_VALID_SEVERITIES))
        )

    pre_state = _read_syslog(transport, switch_ip)

    cmd = (
        f"sudo config syslog add {server_ip}"
        f" -p {port} -r {vrf} -o {protocol} -l {severity}"
    )
    res = transport.ssh.run(switch_ip, cmd)

    if res.exit_status != 0:
        raise RuntimeError(
            f"syslog add failed ({res.exit_status}): {res.stderr[:300]}"
        )

    post_state = _read_syslog(transport, switch_ip)

    expected = (
        server_ip in post_state
        and str(port) in post_state
        and protocol in post_state
        and vrf in post_state
        and severity in post_state
    )
    if not expected:
        raise RuntimeError(
            "syslog add command completed but requested server was not "
            "confirmed in 'show syslog' output"
        )

    return {
        "summary": {
            "switch_ip": switch_ip,
            "server_ip": server_ip,
            "port": port,
            "vrf": vrf,
            "protocol": protocol,
            "severity": severity,
            "source": "sudo config syslog add + show syslog verification",
        },
        "pre_state": {"show_syslog": pre_state},
        "post_state": {"show_syslog": post_state},
        "stdout": res.stdout,
        "stderr": res.stderr,
    }
