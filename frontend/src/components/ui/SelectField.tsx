import { Check, ChevronDown, Search } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  Children,
  isValidElement,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactElement,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { cx } from "@/lib/cx";

type SelectFieldProps = {
  label: string;
  value: string;
  onChange: (value: string) => void;
  /** Opciones como `<option>` y `<optgroup>`, igual que en un `<select>`. */
  children: ReactNode;
  hint?: ReactNode;
  disabled?: boolean;
};

type Item = { value: string; label: string; group?: string; disabled: boolean };
type Position = { left: number; width: number; top?: number; bottom?: number; maxHeight: number };

/** A partir de esta cantidad de opciones se muestra el buscador. */
const SEARCH_FROM = 9;
const GAP = 8;
const PANEL_MAX = 340;

function textOf(node: ReactNode): string {
  return Children.toArray(node)
    .map((child) =>
      typeof child === "string" || typeof child === "number"
        ? String(child)
        : isValidElement<{ children?: ReactNode }>(child)
          ? textOf(child.props.children)
          : "",
    )
    .join("");
}

function collectItems(children: ReactNode, group?: string): Item[] {
  return Children.toArray(children).flatMap((child) => {
    if (!isValidElement(child)) return [];
    const el = child as ReactElement<{
      value?: string | number;
      label?: string;
      disabled?: boolean;
      children?: ReactNode;
    }>;
    if (el.type === "optgroup") return collectItems(el.props.children, el.props.label);
    if (el.type !== "option") return collectItems(el.props.children, group);
    const label = textOf(el.props.children);
    return [
      {
        value: String(el.props.value ?? label),
        label,
        group,
        disabled: Boolean(el.props.disabled),
      },
    ];
  });
}

function normalize(text: string) {
  return text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

export function SelectField({
  label,
  value,
  onChange,
  children,
  hint,
  disabled,
}: SelectFieldProps) {
  const id = useId();
  const reduced = useReducedMotion();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(-1);
  const [position, setPosition] = useState<Position | null>(null);

  const items = useMemo(() => collectItems(children), [children]);
  const selected = items.find((item) => item.value === value);
  const searchable = items.length >= SEARCH_FROM;
  const visible = useMemo(() => {
    const q = normalize(query.trim());
    if (!q) return items;
    return items.filter((item) => normalize(`${item.label} ${item.group ?? ""}`).includes(q));
  }, [items, query]);

  const place = () => {
    const rect = triggerRef.current?.getBoundingClientRect();
    if (!rect) return;
    const below = window.innerHeight - rect.bottom - GAP * 2;
    const above = rect.top - GAP * 2;
    const up = below < 240 && above > below;
    setPosition({
      left: rect.left,
      width: Math.max(rect.width, 260),
      ...(up ? { bottom: window.innerHeight - rect.top + GAP } : { top: rect.bottom + GAP }),
      maxHeight: Math.min(PANEL_MAX, up ? above : below),
    });
  };

  const openPanel = () => {
    if (disabled) return;
    place();
    setQuery("");
    setActive(
      Math.max(
        0,
        items.findIndex((item) => item.value === value),
      ),
    );
    setOpen(true);
  };

  const close = (focusTrigger = true) => {
    setOpen(false);
    if (focusTrigger) triggerRef.current?.focus();
  };

  const choose = (item: Item | undefined) => {
    if (!item || item.disabled) return;
    if (item.value !== value) onChange(item.value);
    close();
  };

  useLayoutEffect(() => {
    if (!open) return;
    const onMove = () => place();
    window.addEventListener("resize", onMove);
    window.addEventListener("scroll", onMove, true);
    return () => {
      window.removeEventListener("resize", onMove);
      window.removeEventListener("scroll", onMove, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: PointerEvent) => {
      const target = event.target as Node;
      if (panelRef.current?.contains(target) || triggerRef.current?.contains(target)) return;
      close(false);
    };
    document.addEventListener("pointerdown", onPointer);
    (searchable ? searchRef.current : listRef.current)?.focus({ preventScroll: true });
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [open, searchable]);

  useEffect(() => {
    if (!open || active < 0) return;
    listRef.current
      ?.querySelector<HTMLElement>(`[data-index="${active}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  const move = (from: number, step: 1 | -1) => {
    for (let i = from + step; i >= 0 && i < visible.length; i += step) {
      if (!visible[i].disabled) return i;
    }
    return from;
  };

  const onKeyDown = (event: KeyboardEvent) => {
    switch (event.key) {
      case "ArrowDown":
        event.preventDefault();
        setActive((i) => move(i, 1));
        break;
      case "ArrowUp":
        event.preventDefault();
        setActive((i) => move(i, -1));
        break;
      case "Home":
        if (searchable && query) return;
        event.preventDefault();
        setActive(move(-1, 1));
        break;
      case "End":
        if (searchable && query) return;
        event.preventDefault();
        setActive(move(visible.length, -1));
        break;
      case "Enter":
        event.preventDefault();
        choose(visible[active]);
        break;
      case "Escape":
        event.preventDefault();
        close();
        break;
      case "Tab":
        close(false);
        break;
    }
  };

  const onTriggerKey = (event: KeyboardEvent) => {
    if (["ArrowDown", "ArrowUp", "Enter", " "].includes(event.key)) {
      event.preventDefault();
      openPanel();
    }
  };

  const listId = `${id}-list`;
  const optionId = (i: number) => `${id}-opt-${i}`;

  return (
    <div className="block">
      <span id={`${id}-label`} className="mb-1.5 block text-[13px] font-semibold">
        {label}
      </span>
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        onClick={() => (open ? close() : openPanel())}
        onKeyDown={onTriggerKey}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-labelledby={`${id}-label ${id}-value`}
        className={cx(
          "group flex h-12 w-full items-center gap-2 rounded-full bg-sunken pl-5 pr-3 text-left text-[15px] font-semibold outline-none transition-[background-color,box-shadow] duration-200",
          "hover:bg-[#efeceb] focus-visible:bg-white focus-visible:shadow-[0_0_0_1px_var(--sep-strong),0_4px_14px_-6px_rgba(60,20,10,0.18)]",
          open &&
            "bg-white shadow-[0_0_0_1px_var(--sep-strong),0_4px_14px_-6px_rgba(60,20,10,0.18)]",
          "disabled:cursor-not-allowed disabled:text-faint disabled:hover:bg-sunken",
        )}
      >
        <span
          id={`${id}-value`}
          className={cx("min-w-0 flex-1 truncate", !selected && "text-faint")}
        >
          {selected?.label ?? (disabled ? "Cargando…" : "Elegir")}
        </span>
        <span
          className={cx(
            "grid h-7 w-7 shrink-0 place-items-center rounded-full text-muted transition-[transform,background-color] duration-200 ease-out",
            open ? "rotate-180 bg-sunken" : "group-hover:bg-white",
          )}
        >
          <ChevronDown size={16} strokeWidth={2.4} />
        </span>
      </button>
      {hint && <span className="mt-1.5 block px-5 text-[12px] text-muted">{hint}</span>}

      {createPortal(
        <AnimatePresence>
          {open && position && (
            <motion.div
              ref={panelRef}
              initial={{
                opacity: 0,
                y: reduced ? 0 : position.top != null ? -6 : 6,
                scale: reduced ? 1 : 0.98,
              }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, scale: reduced ? 1 : 0.98, transition: { duration: 0.12 } }}
              transition={{ duration: 0.18, ease: [0.23, 1, 0.32, 1] }}
              style={{
                position: "fixed",
                left: position.left,
                width: position.width,
                top: position.top,
                bottom: position.bottom,
                maxHeight: position.maxHeight,
                transformOrigin: position.top != null ? "top center" : "bottom center",
              }}
              className="z-50 flex flex-col overflow-hidden rounded-[22px] bg-white shadow-[0_0_0_1px_rgba(60,20,10,0.06),0_24px_48px_-16px_rgba(60,20,10,0.28)]"
            >
              {searchable && (
                <div className="border-b border-sep p-2">
                  <label className="flex h-10 items-center gap-2 rounded-full bg-sunken px-3.5 text-muted">
                    <Search size={15} strokeWidth={2.2} />
                    <input
                      ref={searchRef}
                      value={query}
                      onChange={(e) => {
                        setQuery(e.target.value);
                        setActive(0);
                      }}
                      onKeyDown={onKeyDown}
                      placeholder="Buscar"
                      aria-label={`Buscar en ${label}`}
                      aria-controls={listId}
                      aria-activedescendant={active >= 0 ? optionId(active) : undefined}
                      className="h-full min-w-0 flex-1 bg-transparent text-[14px] font-medium text-ink outline-none placeholder:text-faint focus-visible:outline-none"
                    />
                  </label>
                </div>
              )}
              <ul
                ref={listRef}
                id={listId}
                role="listbox"
                tabIndex={searchable ? -1 : 0}
                aria-labelledby={`${id}-label`}
                aria-activedescendant={!searchable && active >= 0 ? optionId(active) : undefined}
                onKeyDown={searchable ? undefined : onKeyDown}
                className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-1.5 outline-none [scrollbar-width:thin] focus-visible:outline-none"
              >
                {visible.length === 0 && (
                  <li className="px-4 py-6 text-center text-[13.5px] text-muted">
                    Sin resultados para «{query.trim()}»
                  </li>
                )}
                {visible.map((item, i) => {
                  const isSelected = item.value === value;
                  const showGroup = item.group && item.group !== visible[i - 1]?.group;
                  return (
                    <li key={`${item.group ?? ""}-${item.value}`} role="presentation">
                      {showGroup && (
                        <p
                          role="presentation"
                          className={cx(
                            "px-3.5 pb-1 text-[11px] font-bold uppercase tracking-[0.08em] text-faint",
                            i === 0 ? "pt-2" : "pt-3.5",
                          )}
                        >
                          {item.group}
                        </p>
                      )}
                      <div
                        id={optionId(i)}
                        data-index={i}
                        role="option"
                        aria-selected={isSelected}
                        aria-disabled={item.disabled || undefined}
                        onPointerMove={() => !item.disabled && setActive(i)}
                        onClick={() => choose(item)}
                        className={cx(
                          "flex min-h-10 cursor-pointer items-center gap-3 rounded-[14px] px-3.5 py-2 text-[14.5px] transition-colors duration-100",
                          i === active && !isSelected && "bg-sunken",
                          isSelected ? "bg-brand-soft font-semibold text-brand-ink" : "text-ink",
                          item.disabled && "cursor-not-allowed text-faint",
                        )}
                      >
                        <span className="min-w-0 flex-1">{item.label}</span>
                        {isSelected && <Check size={16} strokeWidth={2.6} className="shrink-0" />}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </motion.div>
          )}
        </AnimatePresence>,
        document.body,
      )}
    </div>
  );
}
