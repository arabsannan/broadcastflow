import { useQuery } from "@tanstack/react-query";
import { getConfig } from "../services/api";
import { queryKeys } from "./queryKeys";

/** Server settings the UI needs; they don't change while the app runs. */
export function useConfig() {
  return useQuery({ queryKey: queryKeys.config, queryFn: getConfig, staleTime: Infinity });
}
