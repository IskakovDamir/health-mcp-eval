from round2.common import Stream, within


def test_stream_depends_on_seed_and_label_only():
    a = [Stream("s", "x").below(1000) for _ in range(3)]
    assert a == [Stream("s", "x").below(1000)] * 3
    first = Stream("s", "x")
    assert [first.below(1000) for _ in range(5)] != [Stream("s", "y").below(1000) for _ in range(5)]


def test_stream_known_values():
    # Fixed here so that a change to the stream, which would change every draw, fails a test.
    s = Stream("round2-practice-2026-12-21", "common:draw")
    assert [s.below(10) for _ in range(8)] == KNOWN


def test_stream_choice_and_shuffle():
    s = Stream("seed", "label")
    items = list(range(20))
    shuffled = s.shuffled(items)
    assert sorted(shuffled) == items and shuffled != items
    counts = [0] * 4
    for _ in range(4000):
        counts[s.choice(range(4))] += 1
    assert all(900 < c < 1100 for c in counts)


def test_within_takes_the_larger_tolerance():
    assert within(1.04, 1.0, {"absolute": 0.05})
    assert within(10.9, 10.0, {"absolute": 0.1, "relative": 0.1})
    assert not within(11.2, 10.0, {"absolute": 0.1, "relative": 0.1})
    assert within(2.4, 2.0, {"absolute": 0.5, "relative": 0.1})


KNOWN = [8, 7, 4, 0, 9, 4, 3, 1]
