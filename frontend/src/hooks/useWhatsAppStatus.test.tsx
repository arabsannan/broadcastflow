import { act, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import { whatsapp } from "../test/fixtures";
import { renderHookWithClient } from "../test/utils";
import { queryKeys } from "./queryKeys";
import {
  CONNECTING_POLL_MS,
  IDLE_POLL_MS,
  useConnectWhatsApp,
  useWhatsAppStatus,
} from "./useWhatsAppStatus";

vi.mock("../services/api");

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});
afterEach(() => {
  vi.useRealTimers();
});

describe("useWhatsAppStatus", () => {
  it("polls quickly while waiting for the QR login", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("awaiting_qr"));
    const { result } = renderHookWithClient(useWhatsAppStatus);
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(CONNECTING_POLL_MS * 3 + 100);
    });

    expect(vi.mocked(api.getWhatsAppStatus).mock.calls.length).toBeGreaterThanOrEqual(4);
  });

  it("polls slowly once connected", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    const { result } = renderHookWithClient(useWhatsAppStatus);
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(IDLE_POLL_MS - 500);
    });

    expect(api.getWhatsAppStatus).toHaveBeenCalledTimes(1);
  });
});

describe("useConnectWhatsApp", () => {
  it("puts the returned state straight into the status cache", async () => {
    vi.mocked(api.connectWhatsApp).mockResolvedValue(whatsapp("starting"));
    const { result, client } = renderHookWithClient(useConnectWhatsApp);

    await act(() => result.current.mutateAsync());

    expect(client.getQueryData(queryKeys.whatsappStatus)).toEqual(whatsapp("starting"));
  });
});
