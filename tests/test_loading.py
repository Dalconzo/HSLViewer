"""Headless tests for incremental document-loading infrastructure."""

from __future__ import annotations

from pathlib import Path
from queue import SimpleQueue
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from hslviewer.app import HighlighterApp
from hslviewer.loading import (
    DocumentLoadFailed,
    DocumentParsed,
    DocumentRead,
    TimeSlicedRunner,
    load_document_in_worker,
    next_line_chunk,
)
from hslviewer.parser import parse_log_text


class ManualClock:
    """Monotonic test clock advanced explicitly by work units."""

    def __init__(self, seconds: float = 0.0) -> None:
        self.seconds = seconds

    def __call__(self) -> float:
        return self.seconds

    def advance(self, seconds: float) -> None:
        self.seconds += seconds


class ScriptedClock:
    """Clock returning a predetermined sequence of timestamps."""

    def __init__(self, *values: float) -> None:
        self.values = iter(values)

    def __call__(self) -> float:
        return next(self.values)


class FifoScheduler:
    """Minimal deterministic implementation of the loading Scheduler protocol."""

    def __init__(self) -> None:
        self._next_handle = 1
        self.pending: list[tuple[int, int, object]] = []
        self.cancelled: set[int] = set()

    def after(self, delay_ms: int, callback) -> int:
        handle = self._next_handle
        self._next_handle += 1
        self.pending.append((handle, delay_ms, callback))
        return handle

    def after_cancel(self, handle: object) -> None:
        self.cancelled.add(int(handle))

    def callback_for(self, handle: int):
        return next(callback for item, _delay, callback in self.pending if item == handle)

    def run_next(self) -> None:
        while self.pending:
            handle, _delay, callback = self.pending.pop(0)
            if handle in self.cancelled:
                continue
            callback()
            return
        raise AssertionError("no scheduled callback remains")

    def run_all(self) -> None:
        while any(handle not in self.cancelled for handle, _delay, _callback in self.pending):
            self.run_next()


class RecordingText:
    """Capture tag operations used by progressive block rendering."""

    def __init__(self) -> None:
        self.tag_adds: list[tuple[object, ...]] = []
        self.tag_configures: list[tuple[str, dict[str, object]]] = []

    def tag_add(self, *args: object) -> None:
        self.tag_adds.append(args)

    def tag_configure(self, tag: str, **options: object) -> None:
        self.tag_configures.append((tag, options))


class TimeSlicedRunnerTests(unittest.TestCase):
    def test_start_is_async_and_budget_yields_to_fifo_scheduler(self) -> None:
        scheduler = FifoScheduler()
        clock = ManualClock()
        step_calls: list[int] = []
        completions = []
        errors = []

        def step() -> bool:
            step_calls.append(len(step_calls) + 1)
            clock.advance(0.003)
            return len(step_calls) < 5

        runner = TimeSlicedRunner(
            scheduler,
            step,
            completions.append,
            lambda error, stats: errors.append((error, stats)),
            budget_ms=5,
            delay_ms=7,
            clock=clock,
        )
        runner.start()

        self.assertEqual(step_calls, [])
        self.assertEqual([(handle, delay) for handle, delay, _ in scheduler.pending], [(1, 0)])
        scheduler.run_next()
        self.assertEqual(step_calls, [1, 2])
        self.assertEqual([delay for _handle, delay, _callback in scheduler.pending], [7])
        self.assertTrue(runner.active)

        scheduler.run_all()

        self.assertEqual(step_calls, [1, 2, 3, 4, 5])
        self.assertFalse(runner.active)
        self.assertEqual(len(completions), 1)
        self.assertEqual(errors, [])
        self.assertEqual(completions[0].chunk_count, 3)
        self.assertAlmostEqual(completions[0].max_chunk_ms, 6.0)

    def test_zero_budget_still_runs_one_unit_per_tick(self) -> None:
        scheduler = FifoScheduler()
        calls = 0
        completed = []

        def step() -> bool:
            nonlocal calls
            calls += 1
            return calls < 3

        runner = TimeSlicedRunner(
            scheduler,
            step,
            completed.append,
            lambda _error, _stats: self.fail("unexpected error"),
            budget_ms=0,
            clock=ManualClock(),
        )
        runner.start()
        scheduler.run_next()
        self.assertEqual(calls, 1)
        scheduler.run_all()
        self.assertEqual(calls, 3)
        self.assertEqual(completed[0].chunk_count, 3)

    def test_cancelled_forced_stale_callback_has_no_side_effects(self) -> None:
        scheduler = FifoScheduler()
        calls: list[str] = []
        runner = TimeSlicedRunner(
            scheduler,
            lambda: calls.append("step") or False,
            lambda _stats: calls.append("complete"),
            lambda _error, _stats: calls.append("error"),
        )
        runner.start()
        handle = scheduler.pending[0][0]
        stale_callback = scheduler.callback_for(handle)

        runner.cancel()
        stale_callback()

        self.assertFalse(runner.active)
        self.assertIn(handle, scheduler.cancelled)
        self.assertEqual(calls, [])
        self.assertEqual(runner.stats.chunk_count, 0)

    def test_completion_and_error_callbacks_are_each_at_most_once(self) -> None:
        complete_scheduler = FifoScheduler()
        completions = []
        complete_runner = TimeSlicedRunner(
            complete_scheduler,
            lambda: False,
            completions.append,
            lambda _error, _stats: self.fail("unexpected error"),
        )
        complete_runner.start()
        complete_callback = complete_scheduler.pending[0][2]
        complete_callback()
        complete_callback()
        self.assertEqual(len(completions), 1)

        error_scheduler = FifoScheduler()
        errors = []

        def fail_step() -> bool:
            raise RuntimeError("synthetic render failure")

        error_runner = TimeSlicedRunner(
            error_scheduler,
            fail_step,
            lambda _stats: self.fail("unexpected completion"),
            lambda error, stats: errors.append((error, stats)),
        )
        error_runner.start()
        error_callback = error_scheduler.pending[0][2]
        error_callback()
        error_callback()
        self.assertEqual(len(errors), 1)
        self.assertRegex(str(errors[0][0]), "synthetic render failure")
        self.assertEqual(errors[0][1].chunk_count, 1)


class NextLineChunkTests(unittest.TestCase):
    def test_line_and_character_limits_preserve_order(self) -> None:
        lines = ("alpha", "b", "charlie", "delta")
        first, cursor = next_line_chunk(lines, 0, max_lines=3, max_characters=6)
        second, cursor_2 = next_line_chunk(lines, cursor, max_lines=2, max_characters=99)

        self.assertEqual((first, cursor), ("alpha", 1))
        self.assertEqual((second, cursor_2), ("b\ncharlie", 3))

    def test_first_oversized_line_still_makes_progress(self) -> None:
        chunk, cursor = next_line_chunk(("oversized", "next"), 0, max_characters=2)
        self.assertEqual(chunk, "oversized")
        self.assertEqual(cursor, 1)

    def test_all_chunks_reconstruct_lines_and_end_with_empty_chunk(self) -> None:
        lines = ("one", "two", "three", "four", "five")
        chunks: list[str] = []
        cursor = 0
        while cursor < len(lines):
            chunk, cursor = next_line_chunk(lines, cursor, max_lines=2)
            chunks.append(chunk)
        self.assertEqual("\n".join(chunks), "\n".join(lines))
        self.assertEqual(next_line_chunk(lines, cursor), ("", len(lines)))

    def test_invalid_cursor_and_limits_raise(self) -> None:
        with self.assertRaises(ValueError):
            next_line_chunk(("one",), -1)
        with self.assertRaises(ValueError):
            next_line_chunk(("one",), 2)
        with self.assertRaises(ValueError):
            next_line_chunk(("one",), 0, max_lines=0)
        with self.assertRaises(ValueError):
            next_line_chunk(("one",), 0, max_characters=0)


class WorkerLoadingTests(unittest.TestCase):
    def test_success_emits_read_then_parsed_with_pipetting_enrichment(self) -> None:
        trace = (
            "\ufeff2026-01-15 09:30:00> SYSTEM : Method start\n"
            "2026-01-15 09:30:01> SYSTEM : Aspirate - complete; "
            "> channel 1: SOURCE, A1, 5.0 uL\n"
            "2026-01-15 09:30:02> SYSTEM : Dispense - complete; "
            "> channel 1: TARGET, B1, 5.0 uL\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.trc"
            raw = trace.encode("utf-8")
            path.write_bytes(raw)
            events = []
            load_document_in_worker(
                path,
                17,
                events.append,
                started_at=10.0,
                clock=ScriptedClock(11.0, 12.0, 13.0),
            )

        self.assertEqual([type(event) for event in events], [DocumentRead, DocumentParsed])
        read, parsed = events
        assert isinstance(read, DocumentRead)
        assert isinstance(parsed, DocumentParsed)
        self.assertEqual(read.generation, 17)
        self.assertEqual(read.byte_size, len(raw))
        self.assertFalse(read.lines[0].startswith("\ufeff"))
        self.assertEqual((read.started_at, read.completed_at), (10.0, 11.0))
        self.assertIs(parsed.parsed_log.lines, read.lines)
        self.assertEqual((parsed.started_at, parsed.completed_at), (12.0, 13.0))
        self.assertEqual(len(parsed.pipetting), 1)
        self.assertEqual((parsed.pipetting[0].start_line, parsed.pipetting[0].end_line), (2, 3))

    def test_read_error_emits_one_failure_and_stops(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.trc"
            events = []
            load_document_in_worker(
                path,
                4,
                events.append,
                started_at=2.0,
                clock=ScriptedClock(3.0),
            )

        self.assertEqual(len(events), 1)
        failure = events[0]
        self.assertIsInstance(failure, DocumentLoadFailed)
        assert isinstance(failure, DocumentLoadFailed)
        self.assertEqual((failure.generation, failure.stage), (4, "read"))
        self.assertIn("Unable to read log", failure.message)

    def test_parse_error_emits_read_then_one_parse_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.trc"
            path.write_text("SYSTEM : synthetic", encoding="utf-8")
            events = []
            with patch(
                "hslviewer.loading.parse_log_lines",
                side_effect=ValueError("synthetic parser failure"),
            ):
                load_document_in_worker(
                    path,
                    9,
                    events.append,
                    started_at=1.0,
                    clock=ScriptedClock(2.0, 3.0, 4.0),
                )

        self.assertEqual([type(event) for event in events], [DocumentRead, DocumentLoadFailed])
        failure = events[-1]
        assert isinstance(failure, DocumentLoadFailed)
        self.assertEqual(failure.stage, "parse")
        self.assertIn("synthetic parser failure", failure.message)


class LoadControllerGenerationTests(unittest.TestCase):
    def test_poll_discards_stale_results_and_accepts_current_generation(self) -> None:
        app = HighlighterApp.__new__(HighlighterApp)
        app._load_generation = 2
        app._load_session = SimpleNamespace(generation=2)
        app._load_queue = SimpleQueue()
        app._load_poll_after = None
        app.root = FifoScheduler()
        accepted: list[DocumentRead] = []
        failures: list[str] = []
        app._begin_document_render = accepted.append
        app._accept_parsed_document = lambda _result: self.fail("unexpected parsed result")
        app._fail_document_load = failures.append
        stale_path = Path("stale.trc")
        current_path = Path("current.trc")
        app._load_queue.put(DocumentLoadFailed(1, stale_path, "read", "stale failure", 1.0))
        app._load_queue.put(DocumentRead(1, stale_path, ("stale",), 5, 0.0, 1.0))
        current = DocumentRead(2, current_path, ("current",), 7, 0.0, 1.0)
        app._load_queue.put(current)

        HighlighterApp._poll_load_queue(app)

        self.assertEqual(accepted, [current])
        self.assertEqual(failures, [])
        self.assertIs(HighlighterApp._current_load_session(app, 2), app._load_session)
        self.assertIsNone(HighlighterApp._current_load_session(app, 1))
        self.assertEqual([delay for _handle, delay, _callback in app.root.pending], [5])


class ProgressiveBlockTaggingTests(unittest.TestCase):
    def test_visible_block_gets_category_range_without_unique_elision_tag(self) -> None:
        app, session = self._make_app_and_session(hidden_categories=set())

        self.assertTrue(HighlighterApp._apply_next_block(app, session))

        block = session.blocks[0]
        category_tag = HighlighterApp._rule_for(app, "System/Other").tag
        self.assertEqual(app.text.tag_adds, [(category_tag, "1.0", "2.0 lineend")])
        self.assertEqual(app.text.tag_configures, [])
        self.assertFalse(block.hidden)
        self.assertFalse(block.tag_applied)

    def test_hidden_block_gets_exact_unique_body_tag_and_elide_setting(self) -> None:
        app, session = self._make_app_and_session(hidden_categories={"System/Other"})

        self.assertTrue(HighlighterApp._apply_next_block(app, session))

        block = session.blocks[0]
        category_tag = HighlighterApp._rule_for(app, "System/Other").tag
        self.assertEqual(
            app.text.tag_adds,
            [
                (category_tag, "1.0", "2.0 lineend"),
                ("block_1_2", "2.0", "2.0 lineend"),
            ],
        )
        self.assertEqual(
            app.text.tag_configures,
            [("block_1_2", {"elide": True})],
        )
        self.assertTrue(block.hidden)
        self.assertTrue(block.tag_applied)

        HighlighterApp._ensure_block_tag(app, block)
        self.assertEqual(len(app.text.tag_adds), 2)

    def test_block_toggle_is_guarded_while_document_is_loading(self) -> None:
        app = HighlighterApp.__new__(HighlighterApp)
        app._load_session = object()
        app.text = RecordingText()
        statuses: list[str] = []
        app._set_status = statuses.append
        block = self._block(1, 3, "System/Other")

        HighlighterApp._toggle_block(app, block)

        self.assertFalse(block.collapsed)
        self.assertFalse(block.tag_applied)
        self.assertEqual(app.text.tag_adds, [])
        self.assertEqual(app.text.tag_configures, [])
        self.assertEqual(
            statuses,
            ["The document is still loading; try again when it is ready"],
        )

    @staticmethod
    def _block(start: int, end: int, category: str):
        from hslviewer.app import Block

        return Block(start, end, category)

    def _make_app_and_session(self, *, hidden_categories: set[str]):
        app = HighlighterApp.__new__(HighlighterApp)
        app.hidden_categories = hidden_categories
        app.text = RecordingText()
        parsed = parse_log_text("SYSTEM : first\nSYSTEM : second")
        result = DocumentParsed(1, Path("synthetic.trc"), parsed, (), 0.0, 1.0)
        session = SimpleNamespace(
            parsed_result=result,
            block_cursor=0,
            blocks=[],
            pipetting_prepare_cursor=99,
            phase="blocks",
        )
        return app, session


if __name__ == "__main__":
    unittest.main()
