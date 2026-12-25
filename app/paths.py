"""Path selection for the small weighted graphs built by routing.py."""

from collections import deque
from heapq import heappop, heappush
from math import inf, isfinite


def nodes_of(graph, start, goal):
    nodes = dict.fromkeys([start, goal])
    for u, edges in graph.items():
        nodes[u] = None
        for v, w in edges:
            if not isfinite(w) or w < 0:
                raise ValueError("A time estimate must be finite and non-negative.")
            nodes[v] = None
    return list(nodes)


def trace(parent, start, goal):
    path = [goal]
    while path[-1] != start:
        if path[-1] not in parent:
            raise ValueError("No eligible path.")
        path.append(parent[path[-1]])
    return tuple(reversed(path))


def dijkstra(graph, start, goal):
    nodes_of(graph, start, goal)
    best = {start: 0}
    parent = {}
    queue = [(0, 0, start)]
    sequence = 0
    while queue:
        cost, _, u = heappop(queue)
        if cost != best[u]:
            continue
        if u == goal:
            return cost, trace(parent, start, goal)
        for v, w in graph.get(u, []):
            candidate = cost + w
            if candidate < best.get(v, inf):
                best[v] = candidate
                parent[v] = u
                sequence += 1
                heappush(queue, (candidate, sequence, v))
    raise ValueError("No eligible path.")


def bellman_ford(graph, start, goal):
    nodes = nodes_of(graph, start, goal)
    best = dict.fromkeys(nodes, inf)
    best[start] = 0
    parent = {}
    for _ in range(len(nodes) - 1):
        changed = False
        for u, edges in graph.items():
            for v, w in edges:
                if best[u] + w < best[v]:
                    best[v] = best[u] + w
                    parent[v] = u
                    changed = True
        if not changed:
            break
    return best[goal], trace(parent, start, goal)


def dag_path(graph, start, goal):
    # A node is ready after we have visited all its incoming edges.
    nodes = nodes_of(graph, start, goal)
    incoming = dict.fromkeys(nodes, 0)
    for edges in graph.values():
        for v, _ in edges:
            incoming[v] += 1
    ready = deque(u for u in nodes if incoming[u] == 0)
    best = dict.fromkeys(nodes, inf)
    best[start] = 0
    parent = {}
    visited = 0
    while ready:
        u = ready.popleft()
        visited += 1
        for v, w in graph.get(u, []):
            if best[u] + w < best[v]:
                best[v] = best[u] + w
                parent[v] = u
            incoming[v] -= 1
            if incoming[v] == 0:
                ready.append(v)
    if visited != len(nodes):
        raise ValueError("DAG routing requires an acyclic graph.")
    return best[goal], trace(parent, start, goal)


def floyd_warshall(graph, start, goal):
    nodes = nodes_of(graph, start, goal)
    dist = {u: dict.fromkeys(nodes, inf) for u in nodes}
    first = {}
    for u in nodes:
        dist[u][u] = 0
        for v, w in graph.get(u, []):
            if w < dist[u][v]:
                dist[u][v] = w
                first[u, v] = v
    for k in nodes:
        for u in nodes:
            for v in nodes:
                via = dist[u][k] + dist[k][v]
                if via < dist[u][v]:
                    dist[u][v] = via
                    first[u, v] = first[u, k]
    if dist[start][goal] == inf:
        raise ValueError("No eligible path.")
    path = [start]
    while path[-1] != goal:
        path.append(first[path[-1], goal])
    return dist[start][goal], tuple(path)


def enumerate_paths(graph, start, goal):
    # Small-graph baseline only. The number of paths can grow exponentially.
    nodes_of(graph, start, goal)
    stack = [(start, 0, (start,))]
    winner = inf
    while stack:
        u, cost, path = stack.pop()
        if u == goal and cost < winner:
            winner = cost
            answer = path
        if u != goal:
            for v, w in graph.get(u, []):
                if v not in path:
                    stack.append((v, cost + w, path + (v,)))
    if winner == inf:
        raise ValueError("No eligible path.")
    return winner, answer


METHODS = {
    "Dijkstra": dijkstra,
    "DAG": dag_path,
    "Bellman-Ford": bellman_ford,
    "Floyd-Warshall": floyd_warshall,
    "Enumeration": enumerate_paths,
}
