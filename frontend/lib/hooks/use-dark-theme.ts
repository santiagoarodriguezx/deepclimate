"use client";

import { useEffect, useState } from "react";

/**
 * Resolves whether the document is currently in dark mode.
 *
 * The shell defaults to dark unless the stored preference is explicitly
 * "light", so the hook starts dark to match the server-rendered markup and
 * avoids a hydration-time palette flip. It then follows `data-theme`
 * mutations triggered by the theme toggle.
 */
export function useDarkTheme() {
  const [dark, setDark] = useState(true);
  useEffect(() => {
    const root = document.documentElement;
    const update = () => setDark(root.dataset.theme !== "light");
    update();
    const observer = new MutationObserver(update);
    observer.observe(root, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);
  return dark;
}
