/** Read a response body that contains one JSON object per line. */
export async function* readNdjson<T>(body: ReadableStream<Uint8Array>): AsyncGenerator<T> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });

      // A network chunk can end mid-line, so keep the last piece for later.
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        if (line.trim()) yield JSON.parse(line) as T;
      }

      if (done) {
        if (buffer.trim()) yield JSON.parse(buffer) as T;
        return;
      }
    }
  } finally {
    reader.releaseLock();
  }
}
