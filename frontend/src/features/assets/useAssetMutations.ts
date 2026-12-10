import { useMutation, useQueryClient } from "@tanstack/react-query";
import { archiveAsset, restoreAsset } from "../../services/assets";

/** Archivar/restaurar con la invalidación de cachés que ambos necesitan. */
export function useAssetMutations(onDone?: () => void) {
  const qc = useQueryClient();
  const refresh = async (id: number) => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["assets"] }),
      qc.invalidateQueries({ queryKey: ["asset", id] }),
      qc.invalidateQueries({ queryKey: ["asset-history", id] }),
      qc.invalidateQueries({ queryKey: ["asset-types"] }),
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] }),
    ]);
  };
  const archive = useMutation({
    mutationFn: (id: number) => archiveAsset(id),
    onSuccess: (_, id) => refresh(id),
    onSettled: () => onDone?.(),
  });
  const restore = useMutation({
    mutationFn: (id: number) => restoreAsset(id),
    onSuccess: (_, id) => refresh(id),
    onSettled: () => onDone?.(),
  });
  return { archive, restore };
}
