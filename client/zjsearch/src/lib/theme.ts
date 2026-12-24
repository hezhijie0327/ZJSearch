// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Light/dark theme — frontend localStorage ("zj-theme") via the shared
 *  package's controller.  UI theme intentionally IGNORES the server's
 *  `simple_style` preference and cookie so the nav toggle, the T shortcut,
 *  `?theme=` override and the pre-paint script all read/write one store.
 *  Palette transitions, the stand-down window and the OLED black tier live in
 *  @hezhijie0327/zjdesign. */

import {
  createThemeController,
  localStorageThemeStorage,
  nextThemeStyle,
  watchSystemTheme as watchSystemThemePackage,
} from "@hezhijie0327/zjdesign/hooks";

import { urlThemeOverride } from "./searchParams";

const THEME_STORAGE = /* @__PURE__ */ localStorageThemeStorage();
const controller = /* @__PURE__ */ createThemeController(THEME_STORAGE);

/** Boot: a `?theme=` link override (light/dark/black — the shareable themed
 *  link) applies once and persists into the same frontend localStorage
 *  `"zj-theme"` store the toggle and T shortcut write.  Unrecognized values
 *  are ignored. */
const bootOverride = typeof window !== "undefined" ? urlThemeOverride() : null;
if (bootOverride === "light" || bootOverride === "dark" || bootOverride === "black") {
  controller.setThemeStyle(bootOverride);
}

/** Advance the frontend localStorage theme preference one step (the T key
 *  shortcut; the same `"zj-theme"` value the nav ThemeToggle writes). */
export function cycleThemeStyle() {
  controller.setThemeStyle(nextThemeStyle(controller.readThemeStyle()));
}

/** Live-follow system theme switches while the page is open (auto mode) —
 *  the package owns the listener (and its unsubscribe), reading the same
 *  localStorage store. */
export function watchSystemTheme(): () => void {
  return watchSystemThemePackage(THEME_STORAGE);
}
