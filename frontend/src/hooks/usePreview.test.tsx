import { act, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import type { PreviewResponse } from "../types";
import { renderHookWithClient } from "../test/utils";
import { PREVIEW_DEBOUNCE_MS, usePreview } from "./usePreview";

vi.mock("../services/api");

function response(message: string): PreviewResponse {
  return {
    items: [{ name: "Ama", phone: "+233241234567", rendered_message: message }],
    unknown_placeholders: [],
    missing_values: {},
    too_long: 0,
    max_message_length: 4096,
  };
}

function deferred<T>() {
  let resolve: (value: T) => void = () => {};
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});
afterEach(() => {
  vi.useRealTimers();
});

async function pause(ms = PREVIEW_DEBOUNCE_MS + 50) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("usePreview", () => {
  it("waits for typing to pause and then fetches once", async () => {
    vi.mocked(api.previewTemplate).mockResolvedValue(response("Hi Ama"));
    let template = "";
    const { rerender, result } = renderHookWithClient(() => usePreview("i1", template));

    for (const next of ["H", "Hi", "Hi {", "Hi {{name}}"]) {
      template = next;
      rerender();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(100);
      });
    }
    await pause();

    await waitFor(() => expect(result.current.data?.items[0].rendered_message).toBe("Hi Ama"));
    expect(api.previewTemplate).toHaveBeenCalledTimes(1);
    expect(api.previewTemplate).toHaveBeenCalledWith("i1", "Hi {{name}}");
  });

  it("never lets a slow earlier response replace a newer one", async () => {
    const slow = deferred<PreviewResponse>();
    vi.mocked(api.previewTemplate).mockImplementation((_, template) =>
      template === "old" ? slow.promise : Promise.resolve(response("new result"))
    );
    let template = "old";
    const { rerender, result } = renderHookWithClient(() => usePreview("i1", template));
    await pause(); // "old" is requested and hangs

    template = "new";
    rerender();
    await pause();
    await waitFor(() => expect(result.current.data?.items[0].rendered_message).toBe("new result"));

    await act(async () => {
      slow.resolve(response("old result"));
    });

    expect(result.current.data?.items[0].rendered_message).toBe("new result");
  });

  it("clears the preview when the template is cleared", async () => {
    vi.mocked(api.previewTemplate).mockResolvedValue(response("Hi Ama"));
    let template = "Hi";
    const { rerender, result } = renderHookWithClient(() => usePreview("i1", template));
    await pause();
    await waitFor(() => expect(result.current.data).toBeDefined());

    template = "   ";
    rerender();

    expect(result.current.data).toBeUndefined();
  });

  it("does nothing without an upload", async () => {
    const { result } = renderHookWithClient(() => usePreview(null, "Hi"));
    await pause();

    expect(result.current.data).toBeUndefined();
    expect(api.previewTemplate).not.toHaveBeenCalled();
  });
});
