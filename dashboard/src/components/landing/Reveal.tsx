"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

/**
 * Fades its content in once it scrolls into view and marks it `.is-visible`, which also
 * starts the drawing animations inside (power curve, data flow). Without IntersectionObserver
 * (old browsers, tests) the content is simply visible.
 */
export function Reveal({ children, className = "", as: Tag = "div" }: { children: ReactNode; className?: string; as?: "div" | "section" | "li" }) {
  const ref = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (typeof IntersectionObserver === "undefined") {
      const timer = setTimeout(() => setVisible(true), 0);
      return () => clearTimeout(timer);
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "0px 0px -10% 0px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return (
    <Tag ref={ref as never} className={`lp-reveal${visible ? " is-visible" : ""} ${className}`}>
      {children}
    </Tag>
  );
}
