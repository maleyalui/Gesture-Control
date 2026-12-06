import math
import time
from collections import deque
from statistics import median

import numpy as np

from config import Config

class GestureController:
    """Converts hand landmarks into stable volume commands."""

    def __init__(self, config: Config = Config(), initial_volume=50):
        
        self.config = config

        self.active = False
        self.activation_started = None

        self.current_volume = float(initial_volume)
        self.target_volume = int(initial_volume)
        self.smoothed_volume = float(initial_volume)

        self.pinch_history = deque(maxlen=5)
        self.last_update = time.monotonic()


    @staticmethod
    def distance(point1, point2):
        return math.hypot(
            point1.x - point2.x,
            point1.y - point2.y
        )

    def reset_activation(self):
        self.active = False
        self.activation_started = None
        self.pinch_history.clear()

    def process(self, landmarks):
        now = time.monotonic()

        dt = min(now - self.last_update, 0.1)
        self.last_update = now

        if landmarks is None:
            self.reset_activation()

            return  {
                "active": False,
                "volume": round(self.current_volume),
                "pinch": 0.0,
                "message": "When ready, show your hand"
            }

        wrist = landmarks[0]
        index_mcp = landmarks[5]
        index_tip = landmarks[8]
        thumb_tip = landmarks[4]
        pinky_mcp = landmarks[17]
        pinky_tip = landmarks[20]

        palm_size = self.distance(index_mcp, pinky_mcp)

        if palm_size < 0.001:
            return {
                "active": False,
                "volume": round(self.current_volume),
                "pinch": 0.0,
                "message": "Please, adjust your hand"
            }

        pinky_ratio = (
            self.distance(pinky_tip, wrist)
            / max(self.distance(pinky_mcp, wrist), 0.001)
        )

        index_ratio = (
            self.distance(index_tip, wrist)
            / max(self.distance(index_mcp, wrist), 0.001)
        )

        pinky_raised = (
                pinky_ratio > self.config.pinky_raise_above
        )

        pinky_folded = (
            pinky_ratio < self.config.pinky_fold_below
        )

        index_open = (
            index_ratio > self.config.index_open_above
        )

        # Require one continuous second of pinky activation.

        if pinky_folded or not index_open:
            self.reset_activation()

        elif pinky_raised and not self.active:

            if self.activation_started is None:
                self.activation_started = now

            elif (
                now - self.activation_started
                >= self.config.activation_hold_seconds
            ):
                self.active = True
        
        if not self.active:
            return{
                "active": False,
                "volume": round(self.current_volume),
                "pinch": 0.0,
                "message": (
                    "Hold your pinky to activate"

                    if self.activation_started is not None
                    else "Raise your pinky to activate"
                )
            }

        
        # Measure thumb-index distance relative to palm size.
        pinch_distance = (
            self.distance(thumb_tip, index_tip) / palm_size
        )

        self.pinch_history.append(pinch_distance)

        # Reject isolate landmark spikes.
        stable_pinch = median(self.pinch_history)

        # Convert pinch distance to volume.
        normalized = (
            stable_pinch - self.config.pinch_min
        ) / (
            self.config.pinch_max - self.config.pinch_min
        )

        normalized = float(np.clip(normalized, 0.0, 1.0))
        desired_volume = normalized * 100.0

        #Exponential smoothing.
        tau = max(self.config.smoothing_seconds, 0.01)
        alpha = 1.0 - math.exp(-dt / tau)

        self.smoothed_volume += (
            alpha * (desired_volume - self.smoothed_volume)
        )

        # Limit how quickly volume can change.

        max_change = self.config.max_rate * dt

        difference = self.smoothed_volume - self.current_volume

        difference = float(
            np.clip(difference, -max_change, max_change)
        )

        self.current_volume += difference
        self.current_volume = float(
            np.clip(self.current_volume, 0, 100)
        )

        self.target_volume = round(self.current_volume)

        return {
            "active": True,
            "volume": self.target_volume,
            "pinch": stable_pinch,
            "message": "Volume control active"
        }