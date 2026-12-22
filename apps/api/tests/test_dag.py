from app.modules.docs.dag import find_cycle, topo_order


def test_no_cycle() -> None:
    assert find_cycle([("a", "b"), ("b", "c"), ("a", "c")]) is None
    assert find_cycle([]) is None


def test_finds_cycle_and_reports_path() -> None:
    cyc = find_cycle([("a", "b"), ("b", "c"), ("c", "a")])
    assert cyc is not None and cyc[0] == cyc[-1] and set(cyc) == {"a", "b", "c"}


def test_cycle_behind_a_clean_branch() -> None:
    assert find_cycle([("x", "y"), ("a", "b"), ("b", "c"), ("c", "b")]) == ["b", "c", "b"]


def test_self_loop() -> None:
    assert find_cycle([("a", "a")]) == ["a", "a"]


def test_diamond_is_not_a_cycle() -> None:
    assert find_cycle([("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")]) is None


def test_deep_chain_does_not_recurse() -> None:
    chain = [(i, i + 1) for i in range(5000)]
    assert find_cycle(chain) is None
    assert find_cycle([*chain, (5000, 0)]) is not None


def test_topo_order_is_stable() -> None:
    assert topo_order(["extract", "load", "check"], [("extract", "load"), ("load", "check")]) == [
        "extract",
        "load",
        "check",
    ]
    assert topo_order(["b", "a", "c"], [("a", "c")]) == ["b", "a", "c"]
