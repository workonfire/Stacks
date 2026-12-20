from concurrent.futures import ThreadPoolExecutor
import logging
from typing import Any, Callable, Optional
from gi.repository import GLib
from ..game.singleplayer import SingleplayerSession, _UNSET


class AITurnController:
    """Schedules singleplayer AI turns and evaluates heavy AI decisions off the GTK main thread."""

    def __init__(
        self,
        *,
        session: SingleplayerSession,
        get_delays: Callable[[], tuple[int, int, int]],
        on_thinking_started: Callable[[], None],
        on_execute_move: Callable[[Any], None],
    ):
        self._session = session
        self._get_delays = get_delays
        self._on_thinking_started = on_thinking_started
        self._on_execute_move = on_execute_move

        self._timer_id: Optional[int] = None
        self._executor: Optional[ThreadPoolExecutor] = None
        self._gen = 0
        self._decision_ready = False
        self._decision: Any = _UNSET
        self._timer_done = False

    def cancel(self):
        self._gen += 1
        self._decision_ready = False
        self._decision = _UNSET
        self._timer_done = False
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None

    def shutdown(self):
        self.cancel()
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None

    def schedule(self, *, initial: bool = False):
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
        initial_ms, between_ms, thinking_ms = self._get_delays()
        delay_ms = initial_ms if initial else between_ms
        if delay_ms <= 0 and thinking_ms <= 0:
            self._timer_id = GLib.idle_add(self.play_turn)
        else:
            self._timer_id = GLib.timeout_add(max(1, delay_ms), self.play_turn)

    def play_turn(self) -> bool:
        self._timer_id = None
        if not self._session.active:
            return False

        _initial_ms, _between_ms, thinking_ms = self._get_delays()

        if thinking_ms <= 0:
            if not self._session.is_heavy_ai_turn():
                self._commit_move(_UNSET)
                return False
            ai_job = self._session.prepare_computer_decision()
            if ai_job is None:
                self._commit_move(None)
                return False
            # Offload Hard AI even in instant mode so the UI never freezes.
            _actor, strategy, view = ai_job
            self._gen += 1
            gen = self._gen
            self._decision_ready = False
            self._decision = _UNSET
            self._timer_done = True
            self._session.computer_thinking = True
            self._on_thinking_started()
            self._get_executor().submit(self._compute_worker, gen, strategy, view)
            return False

        ai_job = self._session.prepare_computer_decision()

        self._gen += 1
        gen = self._gen
        self._timer_done = False
        self._session.computer_thinking = True
        self._on_thinking_started()

        if ai_job is None:
            self._decision = None
            self._decision_ready = True
        else:
            _actor, strategy, view = ai_job
            self._decision = _UNSET
            self._decision_ready = False
            self._get_executor().submit(self._compute_worker, gen, strategy, view)

        self._timer_id = GLib.timeout_add(thinking_ms, self._on_think_timeout, gen)
        return False

    def _get_executor(self) -> ThreadPoolExecutor:
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=1,
                thread_name_prefix="stacks-ai",
            )
        return self._executor

    def _compute_worker(self, gen: int, strategy: Any, view: Any):
        decision: Any = _UNSET
        try:
            decision = strategy.choose_play(view)
        except Exception as exc:
            logging.error("Error computing AI decision: %s", exc)
            decision = _UNSET
        GLib.idle_add(self._on_decision_computed, gen, decision)

    def _on_decision_computed(self, gen: int, decision: Any) -> bool:
        if gen != self._gen or not self._session.active:
            return False
        self._decision = decision
        self._decision_ready = True
        if self._timer_done:
            self._commit_move(decision)
        return False

    def _on_think_timeout(self, gen: int) -> bool:
        self._timer_id = None
        if gen != self._gen or not self._session.active:
            return False
        self._timer_done = True
        if self._decision_ready:
            self._commit_move(self._decision)
        return False

    def _commit_move(self, precomputed_decision: Any):
        self._timer_id = None
        if not self._session.active:
            return
        self._decision_ready = False
        self._decision = _UNSET
        self._timer_done = False
        self._on_execute_move(precomputed_decision)
