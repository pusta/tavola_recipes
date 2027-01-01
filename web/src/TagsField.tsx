import { type KeyboardEvent, useId, useState } from "react";

import { Icon } from "./Icon";
import { addTags } from "./recipeText";

interface TagsFieldProps {
  value: string[];
  onChange: (tags: string[]) => void;
  /** Tags already used in the cookbook, offered while typing. */
  suggestions: string[];
}

/** The recipe's tags as removable chips, with a box for typing more. */
export function TagsField({ value, onChange, suggestions }: TagsFieldProps) {
  const id = useId();
  const [typed, setTyped] = useState("");
  const taken = new Set(value.map((tag) => tag.toLowerCase()));

  function commit(text: string) {
    onChange(addTags(value, text));
    setTyped("");
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== "Enter") return;
    // Enter finishes a tag here; it shouldn't also save the whole recipe.
    event.preventDefault();
    commit(typed);
  }

  return (
    <div className="field">
      <label htmlFor={id}>Tags</label>
      {value.length > 0 && (
        <ul className="chips">
          {value.map((tag) => (
            <li key={tag}>
              <button
                className="chip"
                type="button"
                aria-label={`Remove tag ${tag}`}
                onClick={() => onChange(value.filter((other) => other !== tag))}
              >
                {tag}
                <Icon name="close" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <input
        id={id}
        list={`${id}-known`}
        aria-describedby={`${id}-hint`}
        value={typed}
        // A comma ends a tag as soon as it is typed or pasted.
        onChange={(event) =>
          event.target.value.includes(",") ? commit(event.target.value) : setTyped(event.target.value)
        }
        onKeyDown={onKeyDown}
        // Whatever is left in the box counts too, so nothing typed is lost on saving.
        onBlur={() => typed.trim() && commit(typed)}
        autoCapitalize="none"
        maxLength={200}
      />
      <datalist id={`${id}-known`}>
        {suggestions
          .filter((tag) => !taken.has(tag.toLowerCase()))
          .map((tag) => (
            <option key={tag} value={tag} />
          ))}
      </datalist>
      <p className="hint" id={`${id}-hint`}>
        Press Enter or type a comma after each tag, like “Weeknight” or “Dessert”.
      </p>
    </div>
  );
}
