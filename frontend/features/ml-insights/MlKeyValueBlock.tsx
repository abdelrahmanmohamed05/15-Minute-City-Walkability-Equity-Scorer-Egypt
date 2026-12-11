import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

// Local absolute path shapes only (Windows drive paths and UNC shares). Relative
// POSIX paths and URLs are intentionally left untouched so provenance keys remain
// readable.
const WINDOWS_ABS_PATH = /[A-Za-z]:\\[^\s"']+/g;
const UNC_PATH = /\\\\[^\s"']+/g;

/** Mask absolute local filesystem paths in a display string. */
export function sanitizeDisplayText(value: string): string {
  return value.replace(WINDOWS_ABS_PATH, "[path hidden]").replace(UNC_PATH, "[path hidden]");
}

function humanizeKey(key: string): string {
  const spaced = key
    .replace(/[_-]+/g, " ")
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .trim();
  if (!spaced) {
    return key;
  }
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function formatPrimitive(value: unknown): string {
  if (value === null || value === undefined) {
    return "Unavailable";
  }
  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }
  if (typeof value === "number") {
    return Number.isFinite(value) ? value.toLocaleString("en-US") : String(value);
  }
  if (typeof value === "string") {
    return value.trim() === "" ? "—" : sanitizeDisplayText(value);
  }
  return String(value);
}

type RenderOptions = {
  maxDepth: number;
  maxEntries: number;
  maxArrayItems: number;
};

function renderValue(value: unknown, options: RenderOptions, depth: number): ReactNode {
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <span className="text-stone-400">None</span>;
    }
    if (depth >= options.maxDepth) {
      return <span className="text-stone-400">{value.length} item(s)</span>;
    }
    const shown = value.slice(0, options.maxArrayItems);
    return (
      <ul className="space-y-1">
        {shown.map((item, index) => (
          <li key={index} className="border-l border-stone-200 pl-2">
            {renderValue(item, options, depth + 1)}
          </li>
        ))}
        {value.length > shown.length && (
          <li className="text-stone-400">+{value.length - shown.length} more</li>
        )}
      </ul>
    );
  }

  if (isPlainObject(value)) {
    const entryCount = Object.keys(value).length;
    if (entryCount === 0) {
      return <span className="text-stone-400">None</span>;
    }
    if (depth >= options.maxDepth) {
      return <span className="text-stone-400">nested object ({entryCount} fields)</span>;
    }
    return <KeyValueList data={value} options={options} depth={depth + 1} />;
  }

  return <span>{formatPrimitive(value)}</span>;
}

function KeyValueList({
  data,
  options,
  depth,
}: {
  data: Record<string, unknown>;
  options: RenderOptions;
  depth: number;
}) {
  const entries = Object.entries(data);
  const shown = entries.slice(0, options.maxEntries);
  return (
    <dl className="space-y-1.5">
      {shown.map(([key, value]) => (
        <div
          key={key}
          className="flex flex-col gap-0.5 sm:flex-row sm:items-start sm:justify-between sm:gap-4"
        >
          <dt className="shrink-0 text-[11px] font-medium text-stone-500">{humanizeKey(key)}</dt>
          <dd className="min-w-0 break-words text-xs text-stone-800">
            {renderValue(value, options, depth)}
          </dd>
        </div>
      ))}
      {entries.length > shown.length && (
        <div className="text-[11px] italic text-stone-400">
          +{entries.length - shown.length} more field(s)
        </div>
      )}
    </dl>
  );
}

/**
 * Safely renders an arbitrary JSON value (strings, numbers, booleans, null,
 * arrays, nested objects) with readable labels and bounded depth/size. Absolute
 * local filesystem paths are masked and unexpected values never throw.
 */
export function MlKeyValueBlock({
  data,
  className,
  maxDepth = 3,
  maxEntries = 24,
  maxArrayItems = 12,
}: {
  data: unknown;
  className?: string;
  maxDepth?: number;
  maxEntries?: number;
  maxArrayItems?: number;
}) {
  const options: RenderOptions = { maxDepth, maxEntries, maxArrayItems };

  if (data === null || data === undefined) {
    return <p className={cn("text-xs text-stone-400", className)}>Unavailable</p>;
  }

  if (isPlainObject(data)) {
    if (Object.keys(data).length === 0) {
      return <p className={cn("text-xs text-stone-400", className)}>None reported</p>;
    }
    return (
      <div className={className}>
        <KeyValueList data={data} options={options} depth={0} />
      </div>
    );
  }

  if (Array.isArray(data)) {
    return <div className={className}>{renderValue(data, options, 0)}</div>;
  }

  return <p className={cn("text-xs text-stone-800", className)}>{formatPrimitive(data)}</p>;
}
