import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

type AlertVariant = "info" | "warning" | "danger";

const ALERT_CLASSES: Record<AlertVariant, string> = {
  info: "border-stone-200 bg-stone-50 text-stone-800",
  warning: "border-amber-200 bg-amber-50/80 text-amber-950",
  danger: "border-rose-200 bg-rose-50/80 text-rose-950",
};

export function Alert({
  className,
  variant = "info",
  ...props
}: HTMLAttributes<HTMLDivElement> & { variant?: AlertVariant }) {
  return (
    <div
      role="alert"
      className={cn("rounded-lg border p-4 text-sm", ALERT_CLASSES[variant], className)}
      {...props}
    />
  );
}

export function AlertTitle({ className, ...props }: HTMLAttributes<HTMLHeadingElement>) {
  return <h4 className={cn("font-semibold leading-snug", className)} {...props} />;
}

export function AlertDescription({ className, ...props }: HTMLAttributes<HTMLParagraphElement>) {
  return <div className={cn("mt-1 text-xs leading-relaxed opacity-90", className)} {...props} />;
}
