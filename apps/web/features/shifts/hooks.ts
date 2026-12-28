import { useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";
import type { Schemas } from "@/lib/api/types";
import { addDays } from "@/lib/shifts";

import { shiftService, shiftTemplateService } from "./service";

const keys = queryKeys.shifts;

export const useShiftTemplates = () => useQuery({ queryKey: keys.templates, queryFn: async () => (await shiftTemplateService.list()).data ?? [] });

/* The roster week starting on `start` (YYYY-MM-DD, Kathmandu). */
export const useShiftWeek = (start: string) =>
  useQuery({
    queryKey: keys.week(start),
    queryFn: async () => (await shiftService.list(new Date(start + "T00:00:00+05:45"), new Date(addDays(start, 8) + "T00:00:00+05:45"))).data ?? [],
  });

/* Shifts I am primary on that have started within the last day: the handovers I may write. */
export const useMyRecentShifts = (myId: string) =>
  useQuery({
    queryKey: keys.mineRecent,
    queryFn: async () => {
      const to = new Date();
      const from = new Date(to.getTime() - 24 * 3600_000);
      const all = (await shiftService.list(from, to)).data ?? [];
      return all.filter((s) => s.primary?.id === myId && new Date(s.starts_at) <= to);
    },
  });

export function useAssignShift() {
  const qc = useQueryClient();
  return async (shiftId: string, body: Schemas["AssignmentsIn"]) => {
    const r = await shiftService.assign(shiftId, body);
    if (r.data) await qc.invalidateQueries({ queryKey: keys.all });
    return r;
  };
}

export function useRefreshShifts() {
  const qc = useQueryClient();
  return () => Promise.all([qc.invalidateQueries({ queryKey: keys.templates }), qc.invalidateQueries({ queryKey: keys.all })]);
}

/* Who is on shift now. Refreshes each minute so a shift change shows without a reload. */
export const useCurrentShifts = () =>
  useQuery({ queryKey: keys.current, queryFn: async () => (await shiftService.current()).data ?? [], refetchInterval: 60_000 });
