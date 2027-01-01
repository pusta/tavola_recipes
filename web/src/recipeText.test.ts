import { describe, expect, it } from "vitest";

import {
  addTags,
  formatLines,
  formatMinutes,
  groupLines,
  parseLines,
  siteName,
} from "./recipeText";

describe("parseLines", () => {
  it("reads one item per line, skipping blanks and trimming", () => {
    expect(parseLines("  2 eggs \n\n1 cup flour\n")).toEqual([
      { section: null, text: "2 eggs" },
      { section: null, text: "1 cup flour" },
    ]);
  });

  it("treats a line ending in a colon as a heading for what follows", () => {
    expect(parseLines("salt\nFor the sauce :\n1 can tomatoes\nTo serve:\nbasil")).toEqual([
      { section: null, text: "salt" },
      { section: "For the sauce", text: "1 can tomatoes" },
      { section: "To serve", text: "basil" },
    ]);
  });

  it("keeps colons inside a line", () => {
    expect(parseLines("Note: use ripe tomatoes")).toEqual([
      { section: null, text: "Note: use ripe tomatoes" },
    ]);
  });

  it("returns nothing for empty text or a lone heading", () => {
    expect(parseLines("")).toEqual([]);
    expect(parseLines("For the sauce:\n")).toEqual([]);
  });
});

describe("formatLines", () => {
  it("round-trips through parseLines", () => {
    const lines = [
      { section: null, text: "salt" },
      { section: "For the sauce", text: "1 can tomatoes" },
      { section: "For the sauce", text: "2 cloves garlic" },
      { section: "To serve", text: "basil" },
    ];
    expect(formatLines(lines)).toBe(
      "salt\n\nFor the sauce:\n1 can tomatoes\n2 cloves garlic\n\nTo serve:\nbasil",
    );
    expect(parseLines(formatLines(lines))).toEqual(lines);
  });

  it("starts with the heading when the first line has one", () => {
    expect(formatLines([{ section: "Dough", text: "flour" }])).toBe("Dough:\nflour");
  });
});

describe("groupLines", () => {
  it("groups consecutive lines and tracks their running position", () => {
    expect(
      groupLines([
        { section: null, text: "a" },
        { section: "Sauce", text: "b" },
        { section: "Sauce", text: "c" },
        { section: null, text: "d" },
      ]),
    ).toEqual([
      { section: null, lines: ["a"], offset: 0 },
      { section: "Sauce", lines: ["b", "c"], offset: 1 },
      { section: null, lines: ["d"], offset: 3 },
    ]);
  });
});

describe("formatMinutes", () => {
  it.each([
    [0, "0 min"],
    [45, "45 min"],
    [60, "1 hr"],
    [80, "1 hr 20 min"],
    [200, "3 hr 20 min"],
  ])("%i minutes is %s", (minutes, text) => {
    expect(formatMinutes(minutes)).toBe(text);
  });
});

describe("siteName", () => {
  it("shows the host without www", () => {
    expect(siteName("https://www.example.com/recipes/ragu?x=1")).toBe("example.com");
    expect(siteName("not a url")).toBe("not a url");
  });
});

describe("addTags", () => {
  it("adds typed tags, split on commas and tidied", () => {
    expect(addTags(["Dinner"], " Italian ,  slow   cooker,, ")).toEqual([
      "Dinner",
      "Italian",
      "slow cooker",
    ]);
  });

  it("does not add a tag the recipe already has, whatever its capitalization", () => {
    expect(addTags(["Dinner"], "dinner, DINNER, Dessert, dessert")).toEqual(["Dinner", "Dessert"]);
  });

  it("leaves the tags alone when nothing was typed", () => {
    expect(addTags(["Dinner"], "  ")).toEqual(["Dinner"]);
  });

  it("keeps tags within the length and count the server accepts", () => {
    expect(addTags([], "x".repeat(80))[0]).toHaveLength(50);
    const many = Array.from({ length: 40 }, (_, n) => `tag${n}`).join(",");
    expect(addTags([], many)).toHaveLength(30);
  });
});
