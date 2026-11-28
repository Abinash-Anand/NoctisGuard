import React from "react";
type IconName =
  | "bed"
  | "shield"
  | "moon"
  | "play"
  | "pause"
  | "reset"
  | "chevron"
  | "heart"
  | "activity"
  | "home"
  | "watch"
  | "phone"
  | "bell"
  | "arrow"
  | "check"
  | "settings"
  | "info"
  | "volume"
  | "steps"
  | "close"
  | "sun"
  | "signal"
  | "expand";
export function Icon({
  name,
  size = 18,
  ...props
}: { name: IconName; size?: number } & React.SVGProps<SVGSVGElement>) {
  const paths: Record<IconName, React.ReactNode> = {
    bed: (
      <>
        <path d="M3 18V6m0 9h18v5M3 11h15a3 3 0 0 1 3 3v1M7 11V7h5v4M3 18h18" />
      </>
    ),
    shield: (
      <>
        <path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6z" />
        <path d="m8 12 3 3 5-6" />
      </>
    ),
    moon: <path d="M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Z" />,
    play: <path d="m8 5 11 7-11 7z" />,
    pause: <path d="M8 5v14M16 5v14" />,
    reset: <path d="M4 10a8 8 0 1 1 1 7M4 4v6h6" />,
    chevron: <path d="m8 10 4 4 4-4" />,
    heart: (
      <path d="M20 5c-3-3-7-1-8 2-1-3-5-5-8-2s-1 7 8 14c9-7 11-11 8-14Z" />
    ),
    activity: <path d="M2 12h5l3-8 4 16 3-8h5" />,
    home: (
      <>
        <path d="m3 10 9-7 9 7v11H3Z" />
        <path d="M9 21v-8h6v8" />
      </>
    ),
    watch: (
      <>
        <rect x="6" y="6" width="12" height="12" rx="4" />
        <path d="m8 6 1-4h6l1 4m-8 12 1 4h6l1-4" />
      </>
    ),
    phone: (
      <>
        <rect x="6" y="2" width="12" height="20" rx="3" />
        <path d="M10 5h4m-3 14h2" />
      </>
    ),
    bell: <path d="M5 16h14l-2-4V9a5 5 0 0 0-10 0v3Zm5 4h4" />,
    arrow: <path d="M5 12h14m-5-5 5 5-5 5" />,
    check: <path d="m5 12 4 4L19 6" />,
    settings: (
      <>
        <circle cx="12" cy="12" r="3" />
        <path d="m9 3-1 3-3 1-2 3 2 2-1 4 3 2 3-1 2 4 3-2 1-3 4-1 1-4-3-2-1-4-4 1Z" />
      </>
    ),
    info: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 11v6m0-10v1" />
      </>
    ),
    volume: (
      <path d="M3 9h4l5-4v14l-5-4H3Zm13-1a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14" />
    ),
    steps: (
      <>
        <circle cx="14" cy="4" r="2" />
        <path d="m11 8 4 2 4-1M5 11l5-3-2 7-4 6m4-6 5 1 2 5m-2-11-2 5" />
      </>
    ),
    close: <path d="m6 6 12 12M6 18 18 6" />,
    sun: (
      <>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2" />
      </>
    ),
    signal: <path d="M5 18v-2m5 2v-6m5 6V8m5 10V4" />,
    expand: <path d="M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6" />,
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...props}
    >
      {paths[name]}
    </svg>
  );
}
