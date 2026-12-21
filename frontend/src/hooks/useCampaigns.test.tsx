import { act, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import { campaign } from "../test/fixtures";
import { renderHookWithClient } from "../test/utils";
import { ACTIVE_POLL_MS, useCampaign, useCampaigns, useCreateCampaign } from "./useCampaigns";
import { queryKeys } from "./queryKeys";

vi.mock("../services/api");

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});
afterEach(() => {
  vi.useRealTimers();
});

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("useCampaigns", () => {
  it("polls while a campaign is running", async () => {
    vi.mocked(api.listCampaigns).mockResolvedValue([campaign({ status: "running" })]);
    const { result } = renderHookWithClient(useCampaigns);
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    await advance(ACTIVE_POLL_MS * 2 + 100);

    expect(vi.mocked(api.listCampaigns).mock.calls.length).toBeGreaterThanOrEqual(3);
  });

  it("does not poll when nothing is active", async () => {
    vi.mocked(api.listCampaigns).mockResolvedValue([campaign({ status: "completed" })]);
    const { result } = renderHookWithClient(useCampaigns);
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    await advance(ACTIVE_POLL_MS * 5);

    expect(api.listCampaigns).toHaveBeenCalledTimes(1);
  });
});

describe("useCampaign", () => {
  it("stops polling once the campaign finishes", async () => {
    vi.mocked(api.getCampaign)
      .mockResolvedValueOnce(campaign({ status: "running" }))
      .mockResolvedValue(campaign({ status: "completed" }));
    const { result } = renderHookWithClient(() => useCampaign("c1"));
    await waitFor(() => expect(result.current.data?.status).toBe("running"));

    await advance(ACTIVE_POLL_MS + 100);
    await waitFor(() => expect(result.current.data?.status).toBe("completed"));
    await advance(ACTIVE_POLL_MS * 5);

    expect(api.getCampaign).toHaveBeenCalledTimes(2);
  });
});

describe("useCreateCampaign", () => {
  it("stores the new campaign and refreshes the campaign list", async () => {
    const created = campaign({ id: "new", status: "pending" });
    vi.mocked(api.createCampaign).mockResolvedValue(created);
    const { result, client } = renderHookWithClient(useCreateCampaign);
    client.setQueryData(queryKeys.campaigns, []);
    const invalidate = vi.spyOn(client, "invalidateQueries");

    await act(() => result.current.mutateAsync({ importId: "i1", template: "Hi" }));

    expect(api.createCampaign).toHaveBeenCalledWith("i1", "Hi", undefined);
    expect(client.getQueryData(queryKeys.campaign("new"))).toEqual(created);
    expect(invalidate).toHaveBeenCalledWith({ queryKey: queryKeys.campaigns });
  });

  it("passes the campaign name on", async () => {
    vi.mocked(api.createCampaign).mockResolvedValue(campaign({ id: "new", status: "pending" }));
    const { result } = renderHookWithClient(useCreateCampaign);

    await act(() => result.current.mutateAsync({ importId: "i1", template: "Hi", name: "Choir" }));

    expect(api.createCampaign).toHaveBeenCalledWith("i1", "Hi", "Choir");
  });
});
