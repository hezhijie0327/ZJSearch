# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ZJSearch boot banner.  Mirrors ZJDNS's cmd/zjdns/banner.go: the
artwork lives in its own module and the version is substituted in
plainly."""

_BANNER = r"""
███████╗     ██╗███████╗███████╗ █████╗ ██████╗  ██████╗██╗  ██╗
╚══███╔╝     ██║██╔════╝██╔════╝██╔══██╗██╔══██╗██╔════╝██║  ██║
  ███╔╝      ██║███████╗█████╗  ███████║██████╔╝██║     ███████║
 ███╔╝  ██   ██║╚════██║██╔══╝  ██╔══██║██╔══██╗██║     ██╔══██║
███████╗╚█████╔╝███████║███████╗██║  ██║██║  ██║╚██████╗██║  ██║██╗
╚══════╝ ╚════╝ ╚══════╝╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝╚═╝
  {version}

  SearXNG fork with the ZJSearch React theme and an AI research
  agent
  https://github.com/hezhijie0327/ZJSearch
_____________________________________\o/___________________________
"""


def banner(version: str) -> str:
    # Plain substitution, NOT str.format: the artwork is inert text and any
    # literal '{' added to it later would otherwise be re-interpreted as a
    # format field.
    return _BANNER[1:].replace("{version}", version)
