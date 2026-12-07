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
        "peer inline-flex h-5 w-9 shrink-0 cursor-pointer items-center rounded-full border p-0.5 transition-colors",
        "focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-border-strong",
        "disabled:cursor-not-allowed disabled:opacity-40",
        "data-[state=unchecked]:bg-zinc-800 data-[state=unchecked]:border-zinc-600",
        armedColor
          ? "data-[state=checked]:bg-chaos-armed data-[state=checked]:border-chaos-armed"
          : "data-[state=checked]:bg-accent data-[state=checked]:border-accent",
        className
      )}
    >
      <SwitchPrimitive.Thumb
        className={cn(
          "pointer-events-none block h-3.5 w-3.5 rounded-full transition-transform",
          "data-[state=checked]:translate-x-4 data-[state=checked]:bg-canvas",
          "data-[state=unchecked]:translate-x-0 data-[state=unchecked]:bg-zinc-300"
        )}
      />
    </SwitchPrimitive.Root>
  );
}
