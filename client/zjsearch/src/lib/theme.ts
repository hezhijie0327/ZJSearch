// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Light/dark theme — cookie-backed (server renders the first paint from the
 *  simple_style cookie) via the shared package's controller.  Palette
 *  transitions, the stand-down window and the OLED black tier live in
 *  @hezhijie0327/zjdesign. */

import { cookieThemeStorage, createThemeController, nextThemeStyle } from "@hezhijie0327/zjdesign/hooks";

const controller = /* @__PURE__ */ createThemeController(cookieThemeStorage());

export const applyThemeStyle = controller.applyThemeStyle;

/** Advance the simple_style preference one step (the ShortcutLayer T key;
 *  the same cookie the nav ThemeToggle writes). */
export function cycleThemeStyle() {
  controller.setThemeStyle(nextThemeStyle(controller.readThemeStyle()));
}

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
