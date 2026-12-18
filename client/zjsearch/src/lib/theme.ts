// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Light/dark theme — cookie-backed (server renders the first paint from the
 *  simple_style cookie) via the shared package's controller.  Palette
 *  transitions, the stand-down window and the OLED black tier live in
 *  @hezhijie0327/zjdesign. */

import {
  cookieThemeStorage,
  createThemeController,
  nextThemeStyle,
  watchSystemTheme as watchSystemThemePackage,
} from "@hezhijie0327/zjdesign/hooks";

import { urlThemeOverride } from "./searchParams";

const controller = /* @__PURE__ */ createThemeController(cookieThemeStorage());

/** Boot: a `?theme=` link override (light/dark/black — the shareable themed
 *  link) applies once and persists through the same cookie the toggle
 *  writes, so the server-rendered first paint of every following request
 *  carries it too. Unrecognized values are ignored. */
const bootOverride = typeof window !== "undefined" ? urlThemeOverride() : null;
if (bootOverride === "light" || bootOverride === "dark" || bootOverride === "black") {
  controller.setThemeStyle(bootOverride);
}

/** Advance the simple_style preference one step (the ShortcutLayer T key;
 *  the same cookie the nav ThemeToggle writes). */
export function cycleThemeStyle() {
  controller.setThemeStyle(nextThemeStyle(controller.readThemeStyle()));
}

/** Live-follow system theme switches while the page is open (auto mode) —
 *  the package owns the listener (and its unsubscribe). */
export function watchSystemTheme(): () => void {
  return watchSystemThemePackage(cookieThemeStorage());
}
