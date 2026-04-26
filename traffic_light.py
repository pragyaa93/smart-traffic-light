import threading
import time
from enum import Enum


class SignalState(Enum):
    RED = "red"
    YELLOW = "yellow"
    GREEN = "green"


class TrafficLight:
    def __init__(self, road_name):
        self.road_name = road_name
        self.state = SignalState.RED

    def set_state(self, state):
        self.state = state


class TrafficController(threading.Thread):
    """Round-robin signal controller with ambulance priority.

    Synchronization:
    - The controller owns the active green road state.
    - Access is protected by a lock so GUI and road/vehicle logic can read it
      without racing the controller thread.
    - Emergency requests interrupt the normal cycle and temporarily assign
      green to the ambulance's road while every other road is red.
    """

    def __init__(self, roads, green_time=6.0, yellow_time=2.0, red_time=2.0):
        super().__init__(daemon=True)
        self.road_names = list(roads)
        self.lights = {name: TrafficLight(name) for name in self.road_names}
        self.green_time = green_time
        self.yellow_time = yellow_time
        self.red_time = red_time
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._priority_road = None
        self._priority_active = False
        self._active_road = self.road_names[0]
        self._phase_until = time.time()

    def run(self):
        index = 0
        while not self._stop_event.is_set():
            priority = self._take_priority_request()
            if priority:
                self._serve_priority(priority)
                continue

            road = self.road_names[index % len(self.road_names)]
            self._run_full_signal_sequence(road)
            index += 1

    def stop(self):
        self._stop_event.set()

    def set_timings(self, green_time=None, yellow_time=None, red_time=None):
        with self._lock:
            if green_time is not None:
                self.green_time = float(green_time)
            if yellow_time is not None:
                self.yellow_time = float(yellow_time)
            if red_time is not None:
                self.red_time = float(red_time)

    def set_paused(self, paused):
        if paused:
            self._pause_event.set()
        else:
            self._pause_event.clear()

    def request_priority(self, road_name):
        with self._lock:
            if not self._priority_active:
                self._priority_road = road_name

    def clear_priority(self, road_name):
        with self._lock:
            if self._priority_active and self._active_road == road_name:
                self._priority_active = False

    def get_state(self, road_name):
        with self._lock:
            return self.lights[road_name].state

    def snapshot(self):
        with self._lock:
            remaining = max(0, int(self._phase_until - time.time()))
            return {
                "active_road": self._active_road,
                "states": {name: light.state for name, light in self.lights.items()},
                "priority": self._priority_active,
                "remaining": remaining,
            }

    def _take_priority_request(self):
        with self._lock:
            priority = self._priority_road
            self._priority_road = None
            return priority

    def _serve_priority(self, road_name):
        with self._lock:
            self._priority_active = True
        self._run_full_signal_sequence(road_name)
        with self._lock:
            self._priority_active = False

    def _run_full_signal_sequence(self, road_name):
        self._set_green(road_name, self.green_time)
        self._wait_or_priority(self.green_time, allow_interrupt=False)
        self._set_yellow(road_name, self.yellow_time)
        self._wait_or_priority(self.yellow_time, allow_interrupt=False)
        self._set_all_red(self.red_time)
        self._wait_or_priority(self.red_time, allow_interrupt=False)

    def _wait_or_priority(self, duration, allow_interrupt=True):
        end = time.time() + duration
        while time.time() < end and not self._stop_event.is_set():
            if self._pause_event.is_set():
                time.sleep(0.1)
                end += 0.1
                with self._lock:
                    self._phase_until += 0.1
                continue
            with self._lock:
                if allow_interrupt and self._priority_road:
                    return True
            time.sleep(0.1)
        return False

    def _sleep_with_pause(self, duration):
        end = time.time() + duration
        while time.time() < end and not self._stop_event.is_set():
            if self._pause_event.is_set():
                time.sleep(0.1)
                end += 0.1
                continue
            time.sleep(0.05)

    def _set_green(self, road_name, duration):
        with self._lock:
            for name, light in self.lights.items():
                light.set_state(SignalState.GREEN if name == road_name else SignalState.RED)
            self._active_road = road_name
            self._phase_until = time.time() + duration

    def _set_yellow(self, road_name, duration):
        with self._lock:
            for name, light in self.lights.items():
                light.set_state(SignalState.YELLOW if name == road_name else SignalState.RED)
            self._active_road = road_name
            self._phase_until = time.time() + duration

    def _set_all_red(self, duration=0):
        with self._lock:
            for light in self.lights.values():
                light.set_state(SignalState.RED)
            self._phase_until = time.time() + duration
