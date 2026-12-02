"use client";

import * as SliderPrimitive from "@radix-ui/react-slider";
import { cn } from "../lib/cn";

interface SliderProps {
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
  armedColor?: boolean;
  disabled?: boolean;
  ariaLabel?: string;
  className?: string;
}

export default function Slider({
  value,
  min,
  max,
  step = 1,
  onChange,
  armedColor = false,
  disabled = false,
  ariaLabel = "Slider",
  className,
}: SliderProps) {
  return (
    <SliderPrimitive.Root
      value={[value]}
      min={min}
      max={max}
      step={step}
      disabled={disabled}
      aria-label={ariaLabel}
      onValueChange={(vals) => {
        if (vals.length > 0) {
          onChange(vals[0]);
        }
      }}
      className={cn(
        "relative flex w-full touch-none select-none items-center py-2 cursor-pointer",
        "data-[disabled]:cursor-not-allowed data-[disabled]:opacity-40",
        className
      )}
    >
      <SliderPrimitive.Track className="relative h-0.5 w-full grow overflow-hidden rounded-full bg-border-strong">
        <SliderPrimitive.Range
          className={cn(
            "absolute h-full transition-colors",
            armedColor ? "bg-chaos-armed" : "bg-accent"
          )}
        />
      </SliderPrimitive.Track>
      <SliderPrimitive.Thumb
        className={cn(
          "block h-3 w-3 rounded-full border border-canvas transition-transform",
          "focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-border-strong",
          "hover:scale-110 active:scale-120",
          armedColor ? "bg-chaos-armed" : "bg-text-primary"
        )}
      />
    </SliderPrimitive.Root>
  );
}
