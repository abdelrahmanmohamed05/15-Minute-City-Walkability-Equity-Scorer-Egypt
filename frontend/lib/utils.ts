import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/**
 * Format a numeric value while preserving null/undefined as "Unavailable"
 * so missing data is never coerced to 0.
 */
export function formatMetric(
  value: number | null | undefined,
  options: { decimals?: number; suffix?: string; unavailableLabel?: string } = {}
): string {
  const { decimals = 2, suffix = "", unavailableLabel = "Unavailable" } = options;
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return unavailableLabel;
  }
  return `${value.toFixed(decimals)}${suffix}`;
}

export function formatPopulation(
  value: number | null | undefined,
  unavailableLabel = "Unavailable"
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return unavailableLabel;
  }
  return Math.round(value).toLocaleString("en-US");
}
