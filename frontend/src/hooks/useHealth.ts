import { useQuery } from "@tanstack/react-query";
import { checkHealth } from "../services/api";
import { queryKeys } from "./queryKeys";

export const UNHEALTHY_POLL_MS = 5000;

/** Is the backend reachable? Checked on load and when the window regains
 *  focus; polled only while it is unreachable, to notice when it is back. */
export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: checkHealth,
    retry: false,
    refetchInterval: (query) => (query.state.status === "error" ? UNHEALTHY_POLL_MS : false),
  });
}
