// The brand icons are inlined so they inherit the surrounding text color.
const sources = import.meta.glob<string>("./icons/*.svg", {
  query: "?raw",
  import: "default",
  eager: true,
});

const icons = new Map(
  Object.entries(sources).map(([path, svg]) => [
    path.slice("./icons/".length, -".svg".length),
    svg.replace("<svg ", '<svg class="tv-icon" aria-hidden="true" '),
  ]),
);

export type IconName =
  | "add"
  | "bookmark"
  | "check"
  | "close"
  | "collections"
  | "cook"
  | "edit"
  | "favorite"
  | "filter"
  | "import"
  | "ingredients"
  | "link"
  | "minus"
  | "notes"
  | "print"
  | "recipes"
  | "search"
  | "servings"
  | "share"
  | "shopping"
  | "steps"
  | "tag"
  | "timer"
  | "trash";

/** Decorative by default: pair it with visible text or label the enclosing control. */
export function Icon({ name }: { name: IconName }) {
  return <span className="icon" dangerouslySetInnerHTML={{ __html: icons.get(name) ?? "" }} />;
}
