import { expect, test } from "vitest";
import { readNdjson } from "./ndjson";

function streamOf(bytes: Uint8Array, size: number) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (let i = 0; i < bytes.length; i += size) controller.enqueue(bytes.slice(i, i + size));
      controller.close();
    },
  });
}

test("parses lines and characters split across chunks", async () => {
  const events = [{ data: "Planning… 🔎" }, { data: "line\nbreak" }];
  const text = events.map((event) => JSON.stringify(event)).join("\n");

  for (const size of [1, 3, 1000]) {
    const received = [];
    for await (const event of readNdjson(streamOf(new TextEncoder().encode(text), size))) received.push(event);
    expect(received).toEqual(events);
  }
});
