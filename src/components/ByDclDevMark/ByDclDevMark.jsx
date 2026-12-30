"use client";

import Image from "next/image";
import "./ByDclDevMark.css";

export const BY_DCLDEV_MARK_WIDTH = 270;
export const BY_DCLDEV_MARK_HEIGHT = 191;

export function ByDclDevMark({ className = "" }) {
  const classes = ["by-dcldev-mark", className].filter(Boolean).join(" ");

  return (
    <a
      href="https://dcldev.com"
      target="_blank"
      rel="noopener noreferrer"
      aria-label="Site by DCL Dev"
      className={classes}
    >
      <Image
        src="/by-dcldev.png"
        alt=""
        width={BY_DCLDEV_MARK_WIDTH}
        height={BY_DCLDEV_MARK_HEIGHT}
        className="by-dcldev-mark__img"
      />
    </a>
  );
}

export function SerpSiteCredit({ className = "" }) {
  const classes = ["serp-site-credit", className].filter(Boolean).join(" ");

  return (
    <div className={classes}>
      <ByDclDevMark />
    </div>
  );
}