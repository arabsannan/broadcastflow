import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  cancelCampaign,
  createCampaign,
  getCampaign,
  getCampaignRecipients,
  listCampaigns,
  resumeCampaign,
  retryFailedRecipients,
} from "../services/api";
import { isActiveCampaign } from "../lib/campaignStatus";
import type { CampaignStatus, RecipientStatus } from "../types";
import { queryKeys } from "./queryKeys";

export const ACTIVE_POLL_MS = 1500;

/** All campaigns; polls only while one of them is pending or running. */
export function useCampaigns() {
  return useQuery({
    queryKey: queryKeys.campaigns,
    queryFn: listCampaigns,
    refetchInterval: (query) =>
      query.state.data?.some((c) => isActiveCampaign(c.status)) ? ACTIVE_POLL_MS : false,
  });
}

/** One campaign; polls only while it is pending or running. */
export function useCampaign(id: string) {
  return useQuery({
    queryKey: queryKeys.campaign(id),
    queryFn: () => getCampaign(id),
    refetchInterval: (query) =>
      query.state.data && isActiveCampaign(query.state.data.status) ? ACTIVE_POLL_MS : false,
  });
}

/** Store a changed campaign and refresh everything that lists campaigns. */
function useCampaignChanged() {
  const queryClient = useQueryClient();
  return (campaign: CampaignStatus) => {
    queryClient.setQueryData(queryKeys.campaign(campaign.id), campaign);
    void queryClient.invalidateQueries({ queryKey: queryKeys.campaigns });
  };
}

export function useCreateCampaign() {
  const onChanged = useCampaignChanged();
  return useMutation({
    mutationFn: ({
      importId,
      template,
      name,
    }: {
      importId: string;
      template: string;
      name?: string;
    }) => createCampaign(importId, template, name),
    onSuccess: onChanged,
  });
}

export function useCancelCampaign() {
  const onChanged = useCampaignChanged();
  return useMutation({ mutationFn: (id: string) => cancelCampaign(id), onSuccess: onChanged });
}

export function useResumeCampaign() {
  const onChanged = useCampaignChanged();
  return useMutation({ mutationFn: (id: string) => resumeCampaign(id), onSuccess: onChanged });
}

export function useRetryFailed() {
  const onChanged = useCampaignChanged();
  return useMutation({
    mutationFn: (id: string) => retryFailedRecipients(id),
    onSuccess: onChanged,
  });
}

export const RECIPIENTS_PAGE_SIZE = 50;

/** One page of a campaign's recipients; polls while the campaign is active. */
export function useRecipients(
  id: string,
  { status, offset, active }: { status: RecipientStatus | null; offset: number; active: boolean }
) {
  return useQuery({
    queryKey: queryKeys.recipients(id, status ?? "all", offset),
    queryFn: () =>
      getCampaignRecipients(id, {
        status: status ?? undefined,
        limit: RECIPIENTS_PAGE_SIZE,
        offset,
      }),
    placeholderData: keepPreviousData,
    refetchInterval: active ? ACTIVE_POLL_MS : false,
  });
}
