import type { ReactNode } from "react";

import { ApiError } from "./api";
import { Icon } from "./Icon";

export const UNREACHABLE = "We couldn’t reach your cookbook. Check that the server is running.";

/** A short explanation of what went wrong, marked with an icon as well as color. */
export function Notice({ children }: { children: ReactNode }) {
  return (
    <p className="notice" role="alert">
      <Icon name="close" />
      <span>{children}</span>
    </p>
  );
}

/** Turns a failed request into a sentence for the reader. */
export function explain(error: unknown, byStatus: Record<number, string> = {}): string {
  if (!(error instanceof ApiError)) return UNREACHABLE;
  return (
    byStatus[error.status] ??
    (error.status === 429
      ? "Too many attempts. Wait a few minutes and try again."
      : "Something went wrong. Try again.")
  );
}
