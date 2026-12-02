"use client";

import * as SwitchPrimitive from "@radix-ui/react-switch";
import { cn } from "../lib/cn";

interface SwitchProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label?: string;
  armedColor?: boolean;
  disabled?: boolean;
  className?: string;
}

export default function Switch({
  checked,
  onChange,
  label,
  armedColor = false,
  disabled = false,
  className,
}: SwitchProps) {
  return (
    <SwitchPrimitive.Root
      checked={checked}
      onCheckedChange={onChange}
      disabled={disabled}
      aria-label={label || "Toggle"}
      className={cn(
        "peer inline-flex h-4 w-7 shrink-0 cursor-pointer items-center rounded-full border transition-colors",
        "focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-border-strong",
        "disabled:cursor-not-allowed disabled:opacity-40",
        "data-[state=unchecked]:bg-canvas data-[state=unchecked]:border-border-strong",
        armedColor
          ? "data-[state=checked]:bg-chaos-armed data-[state=checked]:border-chaos-armed"
          : "data-[state=checked]:bg-accent data-[state=checked]:border-accent",
        className
      )}
    >
      <SwitchPrimitive.Thumb
        className={cn(
          "pointer-events-none block h-3 w-3 rounded-full transition-transform",
          "data-[state=checked]:translate-x-3 data-[state=checked]:bg-canvas",
          "data-[state=unchecked]:translate-x-0.5 data-[state=unchecked]:bg-text-muted"
        )}
      />
    </SwitchPrimitive.Root>
  );
}
