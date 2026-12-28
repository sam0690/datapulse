import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { incidentService } from "@/features/incidents/service";
import { shiftService } from "@/features/shifts/service";
import { queryKeys } from "@/lib/api/query-keys";
import { unwrap } from "@/lib/api/unwrap";
import { OPEN_STATES } from "@/lib/incidents";

import { dashboardService } from "./service";

const keys = queryKeys.dashboard;
const LIVE = { refetchInterval: 60_000, placeholderData: keepPreviousData } as const;

type Filters = { pipeline: string; team: string; from: string; to: string };

/* Everything on the dashboard. All of these throw on failure, so a card can say so instead of showing "all clear". */
export function useDashboard({ pipeline, team, from, to }: Filters) {
  const scope = { pipeline_id: pipeline || undefined, team_id: team || undefined };
  const q = { ...scope, from, to };
  const key = [from, to, pipeline, team];
  return {
    // what needs action now: refreshed each minute
    summary: useQuery({ queryKey: keys.summary(...key), queryFn: () => unwrap(dashboardService.summary(q)), ...LIVE }),
    queue: useQuery({
      queryKey: queryKeys.incidents.queue(pipeline, team),
      queryFn: () => unwrap(incidentService.list({ ...scope, status: OPEN_STATES, sort: "severity", limit: 8 })),
      ...LIVE,
    }),
    tasks: useQuery({ queryKey: keys.tasks(pipeline, team), queryFn: () => unwrap(dashboardService.tasks(scope)), ...LIVE }),
    // not the sidebar chip's key: that query turns errors into []
    shift: useQuery({ queryKey: queryKeys.shifts.currentStrict, queryFn: () => unwrap(shiftService.current()), ...LIVE }),
    // trends over the chosen dates
    trends: useQuery({ queryKey: keys.trends(...key), queryFn: () => unwrap(dashboardService.trends(q)), placeholderData: keepPreviousData }),
    top: useQuery({ queryKey: keys.topPipelines(...key), queryFn: () => unwrap(dashboardService.topPipelines(q)), placeholderData: keepPreviousData }),
    causes: useQuery({ queryKey: keys.rootCauses(...key), queryFn: () => unwrap(dashboardService.rootCauses(q)), placeholderData: keepPreviousData }),
  };
}
