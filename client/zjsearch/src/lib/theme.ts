// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Light/dark theme — cookie-backed (server renders the first paint from the
 *  simple_style cookie) via the shared package's controller.  Palette
 *  transitions, the stand-down window and the OLED black tier live in
 *  @hezhijie0327/zjdesign. */

import { cookieThemeStorage, createThemeController } from "@hezhijie0327/zjdesign/hooks";

const controller = /* @__PURE__ */ createThemeController(cookieThemeStorage());

export type { ThemeStyle } from "@hezhijie0327/zjdesign/hooks";
export const applyThemeStyle = controller.applyThemeStyle;

export function applyCenterAlignment(on: boolean) {
  document.documentElement.classList.toggle("centered", on);
}

/** Live-follow system theme switches while the page is open (auto mode). */
export function watchSystemTheme() {
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (controller.readThemeStyle() === "auto") {
      controller.applyThemeStyle("auto");
    }
  });
}
