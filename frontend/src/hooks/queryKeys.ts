/** Every TanStack Query key in the app, so caches are shared and invalidated
 *  consistently. Components use the hooks, never raw key arrays. */
export const queryKeys = {
  campaigns: ["campaigns"] as const,
  campaign: (id: string) => ["campaigns", id] as const,
  recipients: (id: string, status: string, offset: number) =>
    ["campaigns", id, "recipients", status, offset] as const,
  whatsappStatus: ["whatsapp-status"] as const,
  health: ["health"] as const,
  config: ["config"] as const,
  preview: (importId: string, template: string) => ["preview", importId, template] as const,
};
