import { SIMULATOR_COPY } from "@/lib/presentation/labels";
import { ApiError } from "@/services/api";

/**
 * Turn a failed impact request into wording a visitor can act on.
 *
 * The interface server reports a stable `error_code` for the two mistakes
 * someone can actually make on this page: a place outside the city, or too
 * many places at once. Responses from older servers only carried a message,
 * so those are matched as well before falling back to the general wording.
 */
export function simulatorErrorMessage(error: unknown, cityName: string): string {
  if (!(error instanceof ApiError)) {
    return SIMULATOR_COPY.error;
  }

  const text = `${error.message} ${error.detail ?? ""}`.toLowerCase();
  const rejected = error.status >= 400 && error.status < 500;

  if (error.errorCode === "OUTSIDE_CITY" || (rejected && text.includes("outside"))) {
    return SIMULATOR_COPY.outsideCity(cityName);
  }
  if (
    error.errorCode === "TOO_MANY_FACILITIES" ||
    (rejected && (text.includes("at most") || text.includes("too many")))
  ) {
    return SIMULATOR_COPY.maxPlaces;
  }
  if (error.errorCode === "NO_FACILITIES" || (rejected && text.includes("at least one"))) {
    return SIMULATOR_COPY.addOneFirst;
  }
  return SIMULATOR_COPY.error;
}
