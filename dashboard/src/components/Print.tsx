"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

/**
 * Prints one document instead of the whole page (M13). The content is rendered into a
 * `.print-doc` node directly under <body>; the print stylesheet hides everything else.
 * The browser's print dialog offers "Als PDF speichern".
 */
export function usePrint() {
  const [content, setContent] = useState<ReactNode | null>(null);

  useEffect(() => {
    if (content === null) return;
    const clear = () => setContent(null);
    window.addEventListener("afterprint", clear, { once: true });
    // the portal is committed when this effect runs; the timeout only lets the browser lay it out
    // (no requestAnimationFrame: it does not fire in background tabs)
    const timer = setTimeout(() => window.print(), 0);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("afterprint", clear);
    };
  }, [content]);

  const print = useCallback((node: ReactNode) => setContent(node), []);
  const portal = content === null ? null : createPortal(<div className="print-doc">{content}</div>, document.body);
  return { print, portal };
}
