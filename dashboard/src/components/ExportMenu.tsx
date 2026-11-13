"use client";

import { ChevronDown, Download, LoaderCircle } from "lucide-react";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

export interface ExportItem {
  label: string;
  hint?: string;
  /** Builds and saves the file; errors are shown under the button. */
  run: () => void | Promise<void>;
  disabled?: boolean;
}

/**
 * "Exportieren ▾" menu for the page bar (M13). Keyboard: Enter/Space/↓ opens, ↑/↓ move,
 * Escape closes and returns focus to the button.
 */
export function ExportMenu({ items, label = "Exportieren" }: { items: ExportItem[]; label?: string }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    root.current?.querySelector<HTMLButtonElement>('[role="menuitem"]:not(:disabled)')?.focus();
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const enabled = items.some((item) => !item.disabled);

  async function choose(item: ExportItem) {
    setOpen(false);
    setError(null);
    setBusy(true);
    try {
      await item.run();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Der Export ist fehlgeschlagen.");
    } finally {
      setBusy(false);
      button.current?.focus();
    }
  }

  function onMenuKey(event: KeyboardEvent<HTMLDivElement>) {
    const entries = [...(root.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not(:disabled)') ?? [])];
    const index = entries.indexOf(document.activeElement as HTMLButtonElement);
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      button.current?.focus();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      entries[(index + step + entries.length) % entries.length]?.focus();
    } else if (event.key === "Tab") {
      setOpen(false);
    }
  }

  return (
    <div className="menu" ref={root}>
      <button
        ref={button}
        type="button"
        className="btn btn-sm"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        disabled={!enabled || busy}
        onClick={() => setOpen((value) => !value)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown") {
            event.preventDefault();
            setOpen(true);
          }
        }}
      >
        {busy ? <LoaderCircle size={15} className="spin" aria-hidden="true" /> : <Download size={15} aria-hidden="true" />}
        {busy ? "Wird erstellt …" : label}
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      {open ? (
        <div className="menu-list" role="menu" id={menuId} aria-label={label} onKeyDown={onMenuKey}>
          {items.map((item) => (
            <button
              key={item.label}
              type="button"
              role="menuitem"
              className="menu-item"
              disabled={item.disabled}
              onClick={() => void choose(item)}
            >
              <span className="menu-item-label">{item.label}</span>
              {item.hint ? <span className="menu-item-hint">{item.hint}</span> : null}
            </button>
          ))}
        </div>
      ) : null}
      {error ? (
        <p className="menu-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
