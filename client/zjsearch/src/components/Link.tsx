// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { LinkProps } from "@hezhijie0327/zjdesign";
import { isModifiedClick, newTabLinkProps } from "@hezhijie0327/zjdesign/ai";
import type { MouseEvent } from "react";
import { useRouter } from "@/lib/router.tsx";

/** Anchor that performs SPA navigation for internal URLs — the app's
 *  `LinkComponent` (the family contract, package `components/link.tsx`)
 *  with the router wired in. */
export function Link({ href, children, className, ariaLabel, title }: LinkProps) {
  const { navigate } = useRouter();
  const internal = href.startsWith("/");

  const onClick = (event: MouseEvent<HTMLAnchorElement>) => {
    if (!internal || isModifiedClick(event)) {
      return;
    }
    event.preventDefault();
    navigate(href);
  };

  return (
    <a
      className={className}
      href={href}
      onClick={onClick}
      {...(ariaLabel ? { "aria-label": ariaLabel } : {})}
      {...(title ? { title } : {})}
      {...newTabLinkProps(undefined)}
    >
      {children}
    </a>
  );
}
