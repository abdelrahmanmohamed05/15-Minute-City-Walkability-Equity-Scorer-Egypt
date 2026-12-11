import { AlertTriangle, Info, ShieldAlert } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { cn } from "@/lib/utils";
import { sanitizeDisplayText } from "./MlKeyValueBlock";

type Severity = "error" | "warning" | "note";

const SEVERITY_RANK: Record<Severity, number> = { error: 3, warning: 2, note: 1 };

/** Trim, drop blanks and drop duplicates while preserving first-seen order. */
function normalizeItems(items: ReadonlyArray<string | null | undefined> | undefined): string[] {
  if (!items) {
    return [];
  }
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of items) {
    if (typeof raw !== "string") {
      continue;
    }
    const trimmed = raw.trim();
    if (trimmed === "" || seen.has(trimmed)) {
      continue;
    }
    seen.add(trimmed);
    out.push(trimmed);
  }
  return out;
}

/**
 * Remove duplicates across severity groups, keeping the strongest severity for
 * any repeated string so an identical limitation is never shown twice.
 */
function dedupeBySeverity(
  groups: ReadonlyArray<{ severity: Severity; items: string[] }>
): Array<{ severity: Severity; items: string[] }> {
  const best = new Map<string, Severity>();
  for (const group of groups) {
    for (const item of group.items) {
      const existing = best.get(item);
      if (existing === undefined || SEVERITY_RANK[group.severity] > SEVERITY_RANK[existing]) {
        best.set(item, group.severity);
      }
    }
  }
  return groups.map((group) => ({
    severity: group.severity,
    items: group.items.filter((item) => best.get(item) === group.severity),
  }));
}

function LimitationList({ items }: { items: string[] }) {
  return (
    <AlertDescription>
      <ul className="list-disc space-y-1 pl-4">
        {items.map((item, index) => (
          <li key={`${index}-${item}`}>{sanitizeDisplayText(item)}</li>
        ))}
      </ul>
    </AlertDescription>
  );
}

/**
 * Reusable notice for limitations, global limitations and safeguards.
 *
 * Warnings/errors (amber/rose) are visually separated from informational notes
 * (stone), identical strings are collapsed to a single occurrence, and the
 * original source wording is preserved. Renders nothing when every group is
 * empty unless an `emptyLabel` is supplied.
 */
export function MlLimitationsNotice({
  title,
  notes,
  warnings,
  errors,
  className,
  emptyLabel,
}: {
  title?: string;
  notes?: ReadonlyArray<string | null | undefined>;
  warnings?: ReadonlyArray<string | null | undefined>;
  errors?: ReadonlyArray<string | null | undefined>;
  className?: string;
  emptyLabel?: string;
}) {
  const deduped = dedupeBySeverity([
    { severity: "error", items: normalizeItems(errors) },
    { severity: "warning", items: normalizeItems(warnings) },
    { severity: "note", items: normalizeItems(notes) },
  ]);

  const errorItems = deduped[0]?.items ?? [];
  const warningItems = deduped[1]?.items ?? [];
  const noteItems = deduped[2]?.items ?? [];

  const hasAny = errorItems.length + warningItems.length + noteItems.length > 0;
  if (!hasAny) {
    if (!emptyLabel) {
      return null;
    }
    return <p className={cn("text-xs text-stone-500", className)}>{emptyLabel}</p>;
  }

  return (
    <div className={cn("space-y-2", className)}>
      {errorItems.length > 0 && (
        <Alert variant="danger">
          <AlertTitle className="flex items-center gap-1.5">
            <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden />
            Errors
          </AlertTitle>
          <LimitationList items={errorItems} />
        </Alert>
      )}
      {warningItems.length > 0 && (
        <Alert variant="warning">
          <AlertTitle className="flex items-center gap-1.5">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden />
            Warnings
          </AlertTitle>
          <LimitationList items={warningItems} />
        </Alert>
      )}
      {noteItems.length > 0 && (
        <Alert variant="info">
          <AlertTitle className="flex items-center gap-1.5">
            <Info className="h-4 w-4 shrink-0" aria-hidden />
            {title ?? "Notes"}
          </AlertTitle>
          <LimitationList items={noteItems} />
        </Alert>
      )}
    </div>
  );
}
