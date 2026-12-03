import { api } from "@/api/endpoints";
import { useApiResource } from "@/hooks/useApiResource";

export function useCatalogs() {
  const businessTypes = useApiResource(api.businessTypes);
  const zones = useApiResource(api.zones);
  return {
    businessTypes: businessTypes.data ?? [],
    zones: zones.data ?? [],
    loading: businessTypes.loading || zones.loading,
    error: businessTypes.error ?? zones.error,
    reload: () => {
      businessTypes.reload();
      zones.reload();
    },
  };
}
