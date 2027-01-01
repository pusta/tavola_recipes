import type { Line } from "./api";

/**
 * Ingredients and steps are edited as plain text, one per line.
 * A line ending in a colon ("For the sauce:") is a heading for the lines after it.
 */
export function parseLines(text: string): Line[] {
  const lines: Line[] = [];
  let section: string | null = null;
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const heading = line.match(/^(.*\S)\s*:$/);
    if (heading) section = heading[1];
    else lines.push({ section, text: line });
  }
  return lines;
}

export function formatLines(lines: Line[]): string {
  const out: string[] = [];
  let section: string | null = null;
  for (const line of lines) {
    if (line.section && line.section !== section) {
      if (out.length) out.push("");
      out.push(`${line.section}:`);
    }
    section = line.section;
    out.push(line.text);
  }
  return out.join("\n");
}

export interface LineGroup {
  section: string | null;
  lines: string[];
  /** How many lines came before this group, so numbering can continue across groups. */
  offset: number;
}

/** Collects consecutive lines that share a heading. */
export function groupLines(lines: Line[]): LineGroup[] {
  const groups: LineGroup[] = [];
  lines.forEach((line, index) => {
    const last = groups.at(-1);
    if (last && last.section === line.section) last.lines.push(line.text);
    else groups.push({ section: line.section, lines: [line.text], offset: index });
  });
  return groups;
}

/** 80 becomes "1 hr 20 min". */
export function formatMinutes(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (!hours) return `${rest} min`;
  return rest ? `${hours} hr ${rest} min` : `${hours} hr`;
}

/** The site a recipe came from, for showing beside its link. */
export function siteName(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

/**
 * Adds what was typed to a recipe's tags. Commas separate tags, and a tag the recipe
 * already has, in any capitalization, is not added twice.
 */
export function addTags(current: string[], typed: string): string[] {
  const tags = [...current];
  for (const piece of typed.split(",")) {
    const tag = piece.trim().replace(/\s+/g, " ").slice(0, 50).trim();
    const known = tags.some((existing) => existing.toLowerCase() === tag.toLowerCase());
    if (tag && !known && tags.length < 30) tags.push(tag);
  }
  return tags;
}
