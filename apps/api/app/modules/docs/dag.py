from collections import defaultdict
from collections.abc import Hashable, Iterable


def find_cycle[N: Hashable](edges: Iterable[tuple[N, N]]) -> list[N] | None:
    """A cycle as a node path (first == last), or None. Iterative DFS, so deep chains are safe."""
    graph: dict[N, list[N]] = defaultdict(list)
    for a, b in edges:
        graph[a].append(b)
    state: dict[N, int] = {}  # 1 on the current path, 2 finished
    for root in list(graph):
        if root in state:
            continue
        path: list[N] = [root]
        stack = [iter(graph[root])]
        state[root] = 1
        while stack:
            nxt = next(stack[-1], None)
            if nxt is None:
                state[path.pop()] = 2
                stack.pop()
            elif state.get(nxt) == 1:
                return [*path[path.index(nxt) :], nxt]
            elif nxt not in state:
                state[nxt] = 1
                path.append(nxt)
                stack.append(iter(graph[nxt]))
    return None


def topo_order[N: Hashable](nodes: list[N], edges: Iterable[tuple[N, N]]) -> list[N]:
    """Stable topological order (ties keep the given order). Assumes no cycle."""
    out: dict[N, list[N]] = defaultdict(list)
    indeg = dict.fromkeys(nodes, 0)
    for a, b in edges:
        out[a].append(b)
        indeg[b] += 1
    ready = [n for n in nodes if indeg[n] == 0]
    result: list[N] = []
    while ready:
        n = ready.pop(0)
        result.append(n)
        for m in out[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                ready.append(m)
    return result
