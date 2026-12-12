import math
import time
from collections import deque
from statistics import median

import numpy as np

from config import Config


class GestureController:
    """Converts hand landmarks into stable, spike-fre volume commands."""

    def __init__(self, config: Config, initial_volume=50):
        self.config = config or Config()

        self.active = False
        self.activation_started = None
        self.control_started = None
        self.last_seen = None

        self.current_volume = float(initial_volume)
        self.target_volume = int(round(initial_volume))
        self.smoothed_volume = float(initial_volume)
        self.engaged = False
        self._takeover_diff = None
        self.aspect = 4 / 3

        self.pinch_history = deque(maxlen=5)
        self.last_update = time.monotonic()
        self.last_pinch = 0.0

        self._range = None      # calibrated (low, high) pinch value

        # Helpers

    
    def distance(self, point1, point2):
            return math.hypot(
                (point1.x - point2.x) * self.aspect,
                point1.y - point2.y
            )

    def reset_activation(self):
            self.active = False
            self.activation_started = None
            self.control_started = None
            self.pinch_history.clear()


        # Pinch Range

    @property
    def calibrated(self):
            return self._range is not None

    def set_pinch_range(self, low, high):
            low, high = float(low), float(high)
            if high - low < self.config.pinch_min_span:
                raise ValueError("Pinch range is too small")
            self._range = (low, high)

    def clear_pinch_range(self):
            self._range = None

    def effective_range(self):
            """Pinch range acctually used, with a dead margin at both ends."""
            low, high = self._range or (self.config.pinch_min, self.config.pinch_max)
            margin = (high - low) * self.config.end_margin
            return low +margin, high - margin


        # Main entry point

    def _result(self, active, message, pinch=0.0, pinch_live=None):
            return {
                "active": active,
                "volume": (
                    self.target_volume if active else round(self.current_volume)
                ),
                "pinch": pinch,
                "pinch_live": pinch_live,
                "message": message,
            }

    def _begin_control(self, now, system_volume):
            """Start controlling. Begins from the real system volume so the first
            command cannot jump to a weird/stale value. """

            self.active = True
            self.control_started = now
            self.pinch_history.clear()

            if system_volume is not None:
                start = float(np.clip(system_volume, 0, 100))
                self.current_volume = start

            self.engaged = False
            self._takeover_diff = None
            self.smoothed_volume = self.current_volume
            self.target_volume = int(round(self.current_volume))

    def process(self, landmarks, system_volume=None):
            cfg = self.config
            now = time.monotonic()

            dt = min(now - self.last_update, 0.1)
            self.last_update = now

            palm_size = 0.0
            
            if landmarks is not None:
                palm_size = self.distance(landmarks[5], landmarks[17])

            if landmarks is None or palm_size < 0.001:

                # A short tracking dropout must not end an active session.
                if (
                    self.active
                    and self.last_seen is not None
                    and now - self.last_seen <= cfg.lost_grace_seconds
                ):
                    return self._result(True, "Tracking…", self.last_pinch)

                self.reset_activation()
                message = (
                    "when ready, show your hand"
                    if landmarks is None
                    else "Please, adjust your hand"
                )
                return self._result(False, message)

            self.last_seen = now

            wrist = landmarks[0]
            index_mcp = landmarks[5]
            index_tip = landmarks[8]
            thumb_tip = landmarks[4]
            pinky_mcp = landmarks[17]
            pinky_tip = landmarks[20]

            pinch_live = self.distance(thumb_tip, index_tip) / palm_size

            pinky_ratio = (
                self.distance(pinky_tip, wrist)
                / max(self.distance(pinky_mcp, wrist), 0.001)
            )

            index_ratio = (
                self.distance(index_tip, wrist)
                / max(self.distance(index_mcp, wrist), 0.001)
            )

            pinky_raised = pinky_ratio > cfg.pinky_raise_above
            pinky_folded = pinky_ratio < cfg.pinky_fold_below
            index_open = index_ratio > cfg.index_open_above

            # Require a continuous hold of the raised pinky.

            if pinky_folded or not index_open:
                self.reset_activation()

            elif pinky_raised and not self.active:
                if self.activation_started is None:
                    self.activation_started =now
                elif now - self.activation_started >= cfg.activation_hold_seconds:
                    self._begin_control(now, system_volume)

            if not self.active:
                return self._result(
                    False,
                    "Hold your pinky…"

                    if self.activation_started is not None
                    else "Raise your pinky",
                    pinch_live = pinch_live,
                )

            # active : thumb-index distance relative to palm size
            
            self.pinch_history.append(pinch_live)

            # Reject/Ignore isolated landmark spikes.

            stable_pinch = median(self.pinch_history)
            self.last_pinch = stable_pinch

            low, high = self.effective_range()
            normalized = float(np.clip((stable_pinch - low) / (high - low), 0.0, 1.0))
            desisred_volume = normalized * 100.0

            # The soft takeover
            if not self.engaged:
                 diff = desisred_volume - self.current_volume
                 crossed = (
                      self._takeover_diff is not None
                      and self._takeover_diff * diff < 0
                 )
                 self._takeover_diff = diff
                 if abs(diff) <= cfg.takeover_tolerance or crossed:
                      self.engaged = True
                 else :
                    self.smoothed_volume = self.current_volume
                    return self._result(
                          True, f"Match {round(self.current_volume)}%",
                          pinch=stable_pinch, pinch_live=pinch_live,
                    )

            # Hold still briefly after activation while the pinch settles.
            if now - self.control_started >= cfg.settle_seconds:
                tau = max(cfg.smoothing_seconds, 0.01)
                alpha = 1.0 - math.exp(-dt / tau)
                self.smoothed_volume += alpha * (desisred_volume - self.smoothed_volume)

                difference = self.smoothed_volume - self.current_volume
                rate = cfg.max_rate if difference > 0 else cfg.max_rate_down
                max_change = rate * dt
                difference = float(np.clip(difference, - max_change, max_change))

                self.current_volume = float(
                    np.clip(self.current_volume + difference, 0, 100)
                )


            # Deadzone; only report a change once it is at least `step` percent.
            # but always let the very ends (0 and 100) through.

            current = self.current_volume

            if current <= 0.5:
                self.target_volume = 0
            elif current >= 99.5:
                self.target_volume = 100
            elif abs(current - self.target_volume) >= max(cfg.step, 1):
                self.target_volume = int(round(current))

            return self._result(
                True, "Active",
                pinch=stable_pinch, pinch_live=pinch_live,
            )
