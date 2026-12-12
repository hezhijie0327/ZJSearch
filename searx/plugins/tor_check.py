# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin to check whether this instance reaches the web through a Tor
exit-node if the user searches for ``tor-check``.

The verdict is the *egress* one (``check.torproject.org/api/ip``, requested
through the outgoing proxy): an outgoing proxy can route the instance's own
traffic to Tor while the inbound request arrives from a LAN address
(``request.remote_addr``).  The inbound address stays a fallback for onion
deployments, where the visitor itself is a Tor exit-node.
"""

from ipaddress import ip_address
import typing

import re
from flask_babel import gettext
from curl_cffi.requests.exceptions import RequestException

from searx.network import get
from searx.plugins import Plugin, PluginInfo
from searx.result_types import EngineResults

if typing.TYPE_CHECKING:
    from searx.search import SearchWithPlugins
    from searx.extended_types import SXNG_Request
    from searx.plugins import PluginCfg


# Regex for exit node addresses in the list.
reg = re.compile(r"(?<=ExitAddress )\S+")

url_exit_list = "https://check.torproject.org/exit-addresses"
"""URL to load Tor exit list from."""

url_api_ip = "https://check.torproject.org/api/ip"
"""URL answering this instance's egress address and its Tor verdict."""


class SXNGPlugin(Plugin):
    """Rewrite hostnames, remove results or prioritize them."""

    id = "tor_check"
    keywords = ["tor-check", "tor_check", "torcheck", "tor", "tor check"]

    def __init__(self, plg_cfg: "PluginCfg") -> None:
        super().__init__(plg_cfg)
        self.info = PluginInfo(
            id=self.id,
            name=gettext("Tor check plugin"),
            description=gettext(
                "This plugin checks whether this instance reaches the web through a Tor exit-node, and"
                " informs the user if it does; like check.torproject.org, but from SearXNG."
            ),
            preference_section="query",
        )

    def post_search(self, request: "SXNG_Request", search: "SearchWithPlugins") -> EngineResults:
        results = EngineResults()

        if search.search_query.pageno > 1:
            return results

        if search.search_query.query.lower() in self.keywords:

            # The egress address decides first: an outgoing proxy may route
            # this instance's traffic through Tor while the inbound request
            # arrives from a LAN address.  ``api/ip`` answers both the address
            # and the verdict, so the happy path downloads no exit list.
            egress_ip = ""
            using_tor = False
            try:
                info = get(url_api_ip).json()  # type: ignore
                egress_ip = str(info.get("IP", ""))
                using_tor = bool(info.get("IsTor"))
            except (RequestException, ValueError):
                pass

            if using_tor:
                msg = gettext("You are using Tor and it looks like you have the external IP address")
                results.add(
                    results.types.Answer(
                        answer=f"{msg} {egress_ip}",
                        data={"kind": "tor_check", "status": "using_tor", "ip": egress_ip},
                    )
                )
                return results

            # Fallback for onion deployments: the visitor itself is a Tor
            # exit-node, which the egress verdict above cannot see.
            try:
                resp = get(url_exit_list)
                node_list = re.findall(reg, resp.text)  # type: ignore

            except RequestException:
                # No answer, return error
                msg = gettext("Could not download the list of Tor exit-nodes from")
                results.add(
                    results.types.Answer(
                        answer=f"{msg} {url_exit_list}",
                        data={"kind": "tor_check", "status": "error"},
                    )
                )
                return results

            real_ip = ip_address(address=str(request.remote_addr)).compressed

            if real_ip in node_list:
                msg = gettext("You are using Tor and it looks like you have the external IP address")
                status = "using_tor"
                ip = real_ip
            else:
                msg = gettext("You are not using Tor and you have the external IP address")
                status = "not_tor"
                ip = egress_ip or real_ip

            results.add(
                results.types.Answer(
                    answer=f"{msg} {ip}",
                    data={
                        "kind": "tor_check",
                        "status": status,
                        "ip": str(ip),
                        "nodes": str(len(node_list)),
                    },
                )
            )

        return results
