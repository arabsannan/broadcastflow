import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { connectWhatsApp, disconnectWhatsApp, getWhatsAppStatus } from "../services/api";
import type { WhatsAppState } from "../types";
import { queryKeys } from "./queryKeys";

/** States in which the connection is still being set up. */
export const CONNECTING_STATES: ReadonlySet<WhatsAppState> = new Set(["starting", "awaiting_qr"]);
export const CONNECTING_POLL_MS = 1000;
export const IDLE_POLL_MS = 10000;

/** WhatsApp connection state: polled quickly while connecting (so the QR
 *  login is noticed promptly), slowly otherwise to notice a closed browser. */
export function useWhatsAppStatus() {
  return useQuery({
    queryKey: queryKeys.whatsappStatus,
    queryFn: getWhatsAppStatus,
    refetchInterval: (query) =>
      query.state.data && CONNECTING_STATES.has(query.state.data.state)
        ? CONNECTING_POLL_MS
        : IDLE_POLL_MS,
  });
}

export function useConnectWhatsApp() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: connectWhatsApp,
    onSuccess: (status) => queryClient.setQueryData(queryKeys.whatsappStatus, status),
  });
}

export function useDisconnectWhatsApp() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: disconnectWhatsApp,
    onSuccess: (status) => queryClient.setQueryData(queryKeys.whatsappStatus, status),
  });
}
