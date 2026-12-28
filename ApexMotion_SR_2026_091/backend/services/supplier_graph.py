"""Typed, directed graph; traversal reverses upstream dependency edges explicitly.

Walk: Site <-OPERATES- Supplier (<-SOURCES_FROM- Supplier)* -SUPPLIES-> Component
      -USED_IN-> Product -PRODUCED_AT-> Plant -FULFILLS-> CustomerOrder
Bounds follow the LLD: three supplier tiers, 10,000 visited edges, 5 seconds.
"""
import time

VERSION = "graph-2.0"
CONFIDENCE = {"Unverified": 0, "Inferred": 1, "Declared": 2, "Confirmed": 3}
RELATIONS = {
    "OPERATES": ("Supplier", "Site"), "SOURCES_FROM": ("Supplier", "Supplier"),
    "SUPPLIES": ("Supplier", "Component"), "USED_IN": ("Component", "Product"),
    "PRODUCED_AT": ("Product", "Plant"), "FULFILLS": ("Plant", "CustomerOrder"),
    "ALTERNATE_FOR": ("Supplier", "Component"),
}
# Node type -> [(relation, follow in reverse?)]
NEXT = {
    "Site": [("OPERATES", True)],
    "Supplier": [("SOURCES_FROM", True), ("SUPPLIES", False)],
    "Component": [("USED_IN", False)],
    "Product": [("PRODUCED_AT", False)],
    "Plant": [("FULFILLS", False)],
    "CustomerOrder": [],
}
KINDS = ("Component", "Product", "Plant", "CustomerOrder")


class SupplierGraph:
    def __init__(self, seed, max_tiers=3, max_edges=10_000, max_seconds=5.0):
        self.nodes = {n["id"]: n for n in seed["nodes"]}
        self.edges = seed["edges"]
        self.max_tiers, self.max_edges, self.max_seconds = max_tiers, max_edges, max_seconds
        if len(self.nodes) != len(seed["nodes"]) or len({e["id"] for e in self.edges}) != len(self.edges):
            raise ValueError("Duplicate IDs")
        self.out, self.into = {}, {}
        for e in self.edges:
            if e["source"] not in self.nodes or e["target"] not in self.nodes:
                raise ValueError("Edge refers to an unknown node")
            actual = (self.nodes[e["source"]]["type"], self.nodes[e["target"]]["type"])
            if actual != RELATIONS.get(e["relation"]) or e["confidence"] not in CONFIDENCE or not e["evidence"]:
                raise ValueError("Invalid relationship or provenance")
            self.out.setdefault((e["source"], e["relation"]), []).append(e)
            self.into.setdefault((e["target"], e["relation"]), []).append(e)

    def _links(self, node_id):
        """(edge, next node, direction) for every allowed step from this node."""
        for relation, reverse in NEXT[self.nodes[node_id]["type"]]:
            for edge in (self.into if reverse else self.out).get((node_id, relation), []):
                yield edge, edge["source" if reverse else "target"], "reverse" if reverse else "forward"

    def walk_exposure(self, site_id):
        if self.nodes.get(site_id, {}).get("type") != "Site":
            raise ValueError("Unknown site")
        deadline = time.monotonic() + self.max_seconds
        paths, limits, visited = [], set(), 0
        stack = [([site_id], [])]
        while stack:
            ids, links = stack.pop()
            branches = []
            for edge, nxt, direction in self._links(ids[-1]):
                if visited >= self.max_edges or time.monotonic() > deadline:
                    limits.add("edge or time limit")
                    break
                visited += 1
                node = self.nodes[nxt]
                if nxt in ids:  # cycle
                    continue
                if node["type"] == "CustomerOrder" and node.get("product_id") not in ids:
                    continue
                if node["type"] == "Supplier" and \
                        sum(self.nodes[i]["type"] == "Supplier" for i in ids) >= self.max_tiers:
                    limits.add("supplier tier limit")
                    continue
                branches.append((ids + [nxt], links + [dict(edge, traversal=direction)]))
            # Keep only the longest version of each path, and only if it reaches a component.
            if not branches and any(self.nodes[i]["type"] == "Component" for i in ids):
                paths.append({"nodes": [self.nodes[i] for i in ids], "edges": links,
                              "confidence": min((e["confidence"] for e in links), key=CONFIDENCE.get)})
            stack.extend(reversed(branches))

        candidates = {kind: list({n["id"]: n for p in paths for n in p["nodes"] if n["type"] == kind}.values())
                      for kind in KINDS}
        component_ids = {n["id"] for n in candidates["Component"]}
        best = max((p["confidence"] for p in paths), key=CONFIDENCE.get, default=None)
        status = "unresolved" if best is None else "confirmed" if best == "Confirmed" else "potential"
        return {
            "tool_version": VERSION, "site": self.nodes[site_id], "status": status,
            "confidence": best, "partial": bool(limits), "limits_reached": sorted(limits),
            "paths": paths, "candidates": candidates,
            "counts": {kind: len(items) for kind, items in candidates.items()},
            "alternates": [dict(e, supplier=self.nodes[e["source"]]) for e in self.edges
                           if e["relation"] == "ALTERNATE_FOR" and e["target"] in component_ids],
            "uncertainty": "Demo paths are not verified live dependencies; weakest edge sets path confidence."
                           + (" Search hit a limit, so coverage is incomplete." if limits else ""),
        }
