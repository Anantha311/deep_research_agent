import { expect, test } from "vitest";
import { linkCitations, trimPartialCitation } from "./citations";

test.each([
  ["Fact [SOURCE 1].", "Fact [1](#source-1)."],
  ["Fact [SOURCE 1, SOURCE 3].", "Fact [1](#source-1) [3](#source-3)."],
  ["Fact [SOURCE 1, 2].", "Fact [1](#source-1) [2](#source-2)."],
  ["Fact [SOURCE 2: Outlook, 2024 / a.com].", "Fact [2](#source-2)."],
  ["Fact [SOURCE 9].", "Fact [SOURCE 9]."],
  ["A [link](https://a.com) and [1, 2].", "A [link](https://a.com) and [1, 2]."],
])("links citations in %s", (input, expected) => {
  expect(linkCitations(input, 3)).toBe(expected);
});

test("hides only an unfinished citation", () => {
  expect(trimPartialCitation("Fact [SOUR")).toBe("Fact ");
  expect(trimPartialCitation("Fact [SOURCE 1]")).toBe("Fact [SOURCE 1]");
});
