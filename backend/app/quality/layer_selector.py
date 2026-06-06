from __future__ import annotations
import time
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


LAYERS = [
    {"rid": "low", "max_bitrate": 150_000, "width": 320, "height": 180},
    {"rid": "mid", "max_bitrate": 500_000, "width": 640, "height": 360},
    {"rid": "high", "max_bitrate": 1_500_000, "width": 1280, "height": 720},
]


@dataclass
class LayerSelector:
    """Selects simulcast layer with hysteresis to prevent oscillation."""

    UPSHIFT_HYSTERESIS: float = 1.3
    DOWNSHIFT_THRESHOLD: float = 0.8
    HOLD_DURATION_MS: float = 2000.0

    current_layer: int = 1
    upshift_candidate_since: float | None = None
    needs_keyframe: bool = False

    def select_layer(self, allocated_bitrate_bps: int) -> int:
        now_ms = time.monotonic() * 1000
        current_max = LAYERS[self.current_layer]["max_bitrate"]

        if allocated_bitrate_bps < current_max * self.DOWNSHIFT_THRESHOLD:
            new_layer = self._best_layer_for(allocated_bitrate_bps)
            if new_layer < self.current_layer:
                self.current_layer = new_layer
                self.upshift_candidate_since = None
                self.needs_keyframe = True
                return self.current_layer

        next_layer = min(self.current_layer + 1, len(LAYERS) - 1)
        if next_layer > self.current_layer:
            next_required = int(LAYERS[next_layer]["max_bitrate"] * self.UPSHIFT_HYSTERESIS)
            if allocated_bitrate_bps >= next_required:
                if self.upshift_candidate_since is None:
                    self.upshift_candidate_since = now_ms
                elif now_ms - self.upshift_candidate_since >= self.HOLD_DURATION_MS:
                    self.current_layer = next_layer
                    self.upshift_candidate_since = None
                    self.needs_keyframe = True
                    return self.current_layer
            else:
                self.upshift_candidate_since = None

        return self.current_layer

    def _best_layer_for(self, bitrate_bps: int) -> int:
        for i in range(len(LAYERS) - 1, -1, -1):
            if bitrate_bps >= LAYERS[i]["max_bitrate"] * self.DOWNSHIFT_THRESHOLD:
                return i
        return 0

    def consume_keyframe_request(self) -> bool:
        if self.needs_keyframe:
            self.needs_keyframe = False
            return True
        return False
