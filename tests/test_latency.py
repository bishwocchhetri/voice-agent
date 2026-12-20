from voice_agent.latency import LatencyTracker


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_records_stage_times():
    clock = FakeClock()
    tracker = LatencyTracker(clock=clock)
    with tracker.time("stt"):
        clock.now += 0.25
    with tracker.time("router"):
        clock.now += 0.01
    report = tracker.as_dict()
    assert report["stt"] == 250.0
    assert report["router"] == 10.0
    assert report["total"] == 260.0


def test_same_stage_accumulates():
    clock = FakeClock()
    tracker = LatencyTracker(clock=clock)
    with tracker.time("policy"):
        clock.now += 0.1
    with tracker.time("policy"):
        clock.now += 0.2
    assert tracker.as_dict()["policy"] == 300.0


def test_format_lists_stages_and_total():
    clock = FakeClock()
    tracker = LatencyTracker(clock=clock)
    with tracker.time("stt"):
        clock.now += 1.0
    text = tracker.format()
    assert "stt 1000ms" in text
    assert "total 1000ms" in text


def test_time_is_recorded_even_on_error():
    clock = FakeClock()
    tracker = LatencyTracker(clock=clock)
    try:
        with tracker.time("tool"):
            clock.now += 0.05
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert tracker.as_dict()["tool"] == 50.0
