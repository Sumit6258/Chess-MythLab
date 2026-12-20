// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useEffect, useRef, useState } from "react";

/** The rendered width of an element, so charts lay out at real size and their text stays readable. */
export function useWidth<T extends HTMLElement>(fallback: number) {
  const ref = useRef<T | null>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const element = ref.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const update = () => {
      if (element.clientWidth > 0) setWidth(Math.round(element.clientWidth));
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}
