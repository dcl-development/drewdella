"use client";

import { useCallback, useEffect, useState } from "react";

const MQ = "(max-width: 768px)";

/**
 * On /home mobile, pins the open search shell to the visible viewport top and
 * sizes the suggestions list above the on-screen keyboard (iOS/Android).
 */
export function useHomeMobileSearchDock({ enabled, active, shellRef }) {
  const [docked, setDocked] = useState(false);

  const syncViewport = useCallback(() => {
    const shell = shellRef.current;
    const vv = window.visualViewport;
    if (!shell || !vv) return;

    const topInset = Math.max(0, vv.offsetTop);
    document.documentElement.style.setProperty(
      "--home-search-dock-top",
      `${topInset + 8}px`
    );

    const shellRect = shell.getBoundingClientRect();
    const visibleBottom = vv.offsetTop + vv.height;
    const dropdownMax = Math.max(120, visibleBottom - shellRect.bottom - 12);
    document.documentElement.style.setProperty(
      "--home-search-dropdown-max",
      `${dropdownMax}px`
    );
  }, [shellRef]);

  const clearViewportVars = useCallback(() => {
    document.documentElement.style.removeProperty("--home-search-dock-top");
    document.documentElement.style.removeProperty("--home-search-dropdown-max");
  }, []);

  useEffect(() => {
    if (!enabled || !active) {
      setDocked(false);
      document.body.classList.remove("search-home-docked");
      clearViewportVars();
      return undefined;
    }

    const mq = window.matchMedia(MQ);
    const apply = () => {
      const isMobile = mq.matches;
      setDocked(isMobile);
      if (isMobile) {
        document.body.classList.add("search-home-docked");
        requestAnimationFrame(syncViewport);
      } else {
        document.body.classList.remove("search-home-docked");
        clearViewportVars();
      }
    };

    apply();
    mq.addEventListener("change", apply);
    return () => {
      mq.removeEventListener("change", apply);
      document.body.classList.remove("search-home-docked");
      clearViewportVars();
    };
  }, [enabled, active, syncViewport, clearViewportVars]);

  useEffect(() => {
    if (!enabled || !active || !docked) return undefined;

    const vv = window.visualViewport;
    syncViewport();
    vv?.addEventListener("resize", syncViewport);
    vv?.addEventListener("scroll", syncViewport);
    window.addEventListener("resize", syncViewport);

    return () => {
      vv?.removeEventListener("resize", syncViewport);
      vv?.removeEventListener("scroll", syncViewport);
      window.removeEventListener("resize", syncViewport);
    };
  }, [enabled, active, docked, syncViewport]);

  return docked;
}