import { cx } from "@/lib/cx";

export function RailCorner({ bottom }: { bottom?: boolean }) {
  return (
    <svg
      width="34"
      height="28"
      viewBox="0 0 34 28"
      aria-hidden
      className={cx(
        "absolute right-0 text-hoja max-md:hidden",
        bottom ? "-bottom-[27px] -scale-y-100" : "-top-[27px]",
      )}
    >
      <path d="M28 0 V28 H0 A28 28 0 0 0 28 0 Z M28 0 H34 V28 H28 Z" fill="currentColor" />
    </svg>
  );
}
