"use client";

import * as TabsPrimitive from "@radix-ui/react-tabs";
import { cn } from "../lib/cn";

interface SegmentedControlProps<T extends string | number> {
  options: { label: string; value: T }[];
  value: T;
  onChange: (val: T) => void;
  size?: "sm" | "xs";
  className?: string;
  ariaLabel?: string;
}

export default function SegmentedControl<T extends string | number>({
  options,
  value,
  onChange,
  size = "xs",
  className,
  ariaLabel = "Segmented control",
}: SegmentedControlProps<T>) {
  return (
    <TabsPrimitive.Root
      value={String(value)}
      onValueChange={(val) => {
        const match = options.find((opt) => String(opt.value) === val);
        if (match) {
          onChange(match.value);
        }
      }}
    >
      <TabsPrimitive.List
        aria-label={ariaLabel}
        className={cn(
          "inline-flex h-7 items-center gap-0.5 rounded-[4px] bg-canvas p-0.5 border border-border-subtle",
          className
        )}
      >
        {options.map((opt) => (
          <TabsPrimitive.Trigger
            key={String(opt.value)}
            value={String(opt.value)}
            className={cn(
              "inline-flex h-[22px] items-center justify-center rounded-[3px] border border-transparent font-mono transition-colors cursor-pointer",
              "focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-border-strong",
              "text-text-secondary hover:text-text-primary hover:bg-elevated/60",
              "data-[state=active]:bg-elevated data-[state=active]:border-border-strong data-[state=active]:text-text-primary data-[state=active]:font-semibold",
              size === "xs" ? "px-2 text-[11px]" : "px-2.5 text-xs"
            )}
          >
            {opt.label}
          </TabsPrimitive.Trigger>
        ))}
      </TabsPrimitive.List>
    </TabsPrimitive.Root>
  );
}
