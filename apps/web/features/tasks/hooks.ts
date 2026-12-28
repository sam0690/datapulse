import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";
import type { Schemas, Task } from "@/lib/api/types";
import { problemDetail } from "@/lib/api/unwrap";

import { boardService, taskService } from "./service";

const { boards: boardsKey, board: boardKeys, tasks: taskKeys } = queryKeys;

/* Boards */

export const useBoards = () => useQuery({ queryKey: boardsKey, queryFn: async () => (await boardService.list()).data ?? [] });

export const useBoard = (ref: string) => useQuery({ queryKey: boardKeys.info(ref), queryFn: async () => (await boardService.get(ref)).data });

export const useBoardStatuses = (ref: string) =>
  useQuery({ queryKey: boardKeys.statuses(ref), queryFn: async () => (await boardService.statuses(ref)).data ?? [] });

/* Columns with their cards. Null when the board does not exist. */
export const useBoardView = (ref: string) =>
  useQuery({
    queryKey: boardKeys.view(ref),
    queryFn: async () => {
      const r = await boardService.view(ref);
      if (r.response.status === 404) return null;
      if (!r.data) throw new Error("Could not load the board");
      return r.data;
    },
    refetchInterval: 60_000, // safety net if the socket is down
  });

export function useCreateBoard() {
  const qc = useQueryClient();
  return async (body: Schemas["BoardCreate"]) => {
    const r = await boardService.create(body);
    if (r.data) await qc.invalidateQueries({ queryKey: boardsKey });
    return r;
  };
}

export function useRefreshBoard(ref: string) {
  const qc = useQueryClient();
  return () => void qc.invalidateQueries({ queryKey: boardKeys.view(ref) });
}

/* Tasks */

type ListFilters = { board: string; q: string; status: string; mine: boolean; overdue: boolean };

export const useTaskList = ({ board, q, status, mine, overdue }: ListFilters) =>
  useInfiniteQuery({
    queryKey: taskKeys.list(board, q, status, mine, overdue),
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const r = await taskService.list({
        board,
        q: q || undefined,
        status_id: status ? [status] : undefined,
        assigned_to_me: mine || undefined,
        overdue: overdue || undefined,
        limit: 50,
        cursor: pageParam,
      });
      if (!r.data) throw new Error("Could not load tasks");
      return r.data;
    },
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });

/* Null when the task does not exist. */
export const useTask = (key: string) =>
  useQuery({
    queryKey: taskKeys.detail(key),
    queryFn: async () => {
      const r = await taskService.get(key);
      if (r.response.status === 404) return null;
      if (!r.data) throw new Error("Could not load the task");
      return r.data;
    },
  });

/* Create, bulk edit and delete: what changes the lists and boards. */
export function useTaskWriters() {
  const qc = useQueryClient();
  const refreshLists = () => {
    void qc.invalidateQueries({ queryKey: boardKeys.all });
    void qc.invalidateQueries({ queryKey: taskKeys.all });
  };
  return {
    async create(body: Schemas["TaskCreate"]) {
      const r = await taskService.create(body);
      if (r.data) refreshLists();
      return r;
    },
    async bulkUpdate(body: Schemas["BulkIn"]) {
      const r = await taskService.bulkUpdate(body);
      if (r.data) refreshLists();
      return r;
    },
    async remove(key: string) {
      const r = await taskService.remove(key);
      if (r.response.ok) refreshLists();
      return r;
    },
  };
}

/* Edits to one open task: optimistic locking, then the answer goes in the cache. */
export function useTaskActions(t: Task, setMsg: (m: string) => void) {
  const qc = useQueryClient();
  const done = (data: Task) => {
    qc.setQueryData(taskKeys.detail(t.key), data);
    for (const queryKey of [boardKeys.all, taskKeys.all, taskKeys.timelines]) void qc.invalidateQueries({ queryKey });
  };
  const fail = (status: number, error: unknown) =>
    setMsg(status === 409 ? problemDetail(error, "Someone changed this task. Reload and try again.") : status === 403 ? "Your role cannot do that." : problemDetail(error, "Could not save."));
  const refresh = () => void qc.invalidateQueries({ queryKey: taskKeys.detail(t.key) });
  return {
    async patch(body: Record<string, unknown>) {
      setMsg("");
      const r = await taskService.update(t.key, t.version, body);
      if (r.data) { done(r.data); return true; }
      if (r.response.status === 409) refresh();
      fail(r.response.status, r.error);
      return false;
    },
    async move(statusId: string) {
      setMsg("");
      const r = await taskService.move(t.key, { status_id: statusId });
      if (r.data) done(r.data);
      else fail(r.response.status, r.error);
    },
    refresh,
  };
}

export function useWatchTask(key: string, watching: boolean) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => (watching ? taskService.unwatch(key) : taskService.watch(key)),
    onSuccess: () => void qc.invalidateQueries({ queryKey: taskKeys.detail(key) }),
  });
}

export const useTaskTimeline = (key: string) =>
  useQuery({ queryKey: taskKeys.timeline(key), queryFn: async () => (await taskService.timeline(key)).data ?? [] });

export function useTaskComments(key: string) {
  const qc = useQueryClient();
  const refresh = () => void qc.invalidateQueries({ queryKey: taskKeys.timeline(key) });
  const add = useMutation({ mutationFn: async (body: string) => taskService.addComment(key, body), onSuccess: refresh });
  const remove = useMutation({ mutationFn: async (id: string) => taskService.removeComment(key, id), onSuccess: refresh });
  return { add, remove };
}

/* My unfinished tasks: overdue first, then by due date. */
export const useMyTasks = () =>
  useQuery({
    queryKey: taskKeys.mine,
    queryFn: async () => {
      const items = (await taskService.list({ assigned_to_me: true, limit: 200 })).data?.items ?? [];
      return items.filter((t) => t.status.category !== "done").sort((a, b) => Number(b.overdue) - Number(a.overdue) || (a.due_date ?? "9").localeCompare(b.due_date ?? "9"));
    },
  });
