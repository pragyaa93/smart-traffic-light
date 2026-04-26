import math
import random
import time
from dataclasses import dataclass

from traffic_light import SignalState


@dataclass(frozen=True)
class Direction:
    dx: int
    dy: int


DIRECTIONS = {
    "N": Direction(0, 1),
    "S": Direction(0, -1),
    "E": Direction(-1, 0),
    "W": Direction(1, 0),
}


LEFT_TURN = {"N": "E", "E": "S", "S": "W", "W": "N"}
RIGHT_TURN = {"N": "W", "W": "S", "S": "E", "E": "N"}
STRAIGHT = {"N": "S", "S": "N", "E": "W", "W": "E"}


class Vehicle:
    _next_id = 1

    def __init__(self, road_name, column, row, is_ambulance=False):
        self.id = Vehicle._next_id
        Vehicle._next_id += 1
        self.road_name = road_name
        self.column = column
        self.row = row
        self.is_ambulance = is_ambulance
        self.turn = random.choice(["straight", "left", "right"])
        self.route_key = None
        self.color = "#f7f7f2" if is_ambulance else random.choice(
            ["#e74c3c", "#3498db", "#f1c40f", "#9b59b6", "#1abc9c", "#ecf0f1"]
        )
        self.accent = "#e53935" if is_ambulance else "#222222"
        self.width = 22
        self.height = 34
        self.speed = 105 if not is_ambulance else 150
        self.x = 0.0
        self.y = 0.0
        self.last_x = 0.0
        self.last_y = 0.0
        self.target_x = 0.0
        self.target_y = 0.0
        self.path = []
        self.path_index = 0
        self.distance_traveled = 0.0
        self.in_intersection = False
        self.finished = False
        self._requested_priority = False
        self._siren_started = time.time()

    def configure_start(self, start_point, stop_point):
        self.x, self.y = start_point
        self.last_x, self.last_y = start_point
        self.target_x, self.target_y = stop_point

    def update_queue_target(self, stop_point):
        if not self.in_intersection and not self.path:
            self.target_x, self.target_y = stop_point

    def maybe_request_priority(self, controller):
        if self.is_ambulance and not self._requested_priority:
            controller.request_priority(self.road_name)
            self._requested_priority = True

    def can_enter(self, signal_state):
        if self.is_ambulance:
            return signal_state in (SignalState.GREEN, SignalState.YELLOW)
        return signal_state == SignalState.GREEN

    def start_crossing(self, geometry):
        self.path = self._build_path(geometry)
        self.path_index = 0
        self.route_key = f"{self.road_name}-{self.column}-{self.turn}"

    def move(self, dt, road, controller, semaphore, geometry):
        if self.finished:
            return

        signal_state = controller.get_state(self.road_name)
        if self.is_ambulance:
            self.maybe_request_priority(controller)

        near_stop = self._distance_to((self.target_x, self.target_y)) < 2.0
        if not self.path and near_stop:
            if self.can_enter(signal_state) and road.can_depart(self) and semaphore.try_enter(self.road_name):
                self.in_intersection = True
                road.release_queue_slot(self)
                self.start_crossing(geometry)
            else:
                return

        if self.path:
            target = self.path[self.path_index]
            next_point = self._next_point_towards(target, dt, signal_state, obey_yellow=False)
            if not road.can_move_to(self, next_point):
                return
            self._move_towards(target, dt, signal_state, obey_yellow=False)
            if self._distance_to(target) < 3:
                self.path_index += 1
                if self.path_index >= len(self.path):
                    self.finished = True
                    if self.in_intersection:
                        semaphore.leave(self.road_name)
                    if self.is_ambulance:
                        controller.clear_priority(self.road_name)
            return

        next_point = self._next_point_towards((self.target_x, self.target_y), dt, signal_state)
        if road.can_move_to(self, next_point):
            self._move_towards((self.target_x, self.target_y), dt, signal_state)

    def draw(self, canvas):
        if self.finished:
            return

        vertical = abs(self.y - self.last_y) >= abs(self.x - self.last_x)
        w, h = (self.width, self.height) if vertical else (self.height, self.width)
        x1, y1 = self.x - w / 2, self.y - h / 2
        x2, y2 = self.x + w / 2, self.y + h / 2
        canvas.create_rectangle(x1, y1, x2, y2, fill=self.color, outline="#111111", width=1.5)

        if self.is_ambulance:
            pulse = int((time.time() - self._siren_started) * 6) % 2
            siren_color = "#ff1744" if pulse else "#1976d2"
            canvas.create_rectangle(x1 + 5, y1 + 4, x2 - 5, y1 + 9, fill=siren_color, outline="")
            canvas.create_text(self.x, self.y + 1, text="A", fill="#d50000", font=("Arial", 12, "bold"))
        else:
            if vertical:
                canvas.create_rectangle(x1 + 4, y1 + 5, x2 - 4, y1 + 13, fill="#dfe6e9", outline="")
            else:
                canvas.create_rectangle(x1 + 5, y1 + 4, x1 + 13, y2 - 4, fill="#dfe6e9", outline="")

    def bounds_at(self, point):
        vertical = abs(point[1] - self.y) >= abs(point[0] - self.x)
        w, h = (self.width, self.height) if vertical else (self.height, self.width)
        return (point[0] - w / 2, point[1] - h / 2, point[0] + w / 2, point[1] + h / 2)

    def _build_path(self, geometry):
        center = geometry["center"]
        exit_points = geometry["exits"]
        if self.turn == "left":
            out_road = LEFT_TURN[self.road_name]
        elif self.turn == "right":
            out_road = RIGHT_TURN[self.road_name]
        else:
            out_road = STRAIGHT[self.road_name]

        lane_offset = geometry["lane_offsets"][self.road_name][self.column]
        outgoing_offset = geometry["outgoing_offsets"][out_road]
        exit_point = self._column_adjusted_exit(exit_points[out_road], out_road)
        outgoing_offset = self._column_adjusted_offset(outgoing_offset, out_road)
        if self.turn == "straight":
            control = (
                center[0] + (lane_offset[0] + outgoing_offset[0]) / 2,
                center[1] + (lane_offset[1] + outgoing_offset[1]) / 2,
            )
        else:
            control = (
                center[0] + lane_offset[0] * 0.35 + outgoing_offset[0] * 0.85,
                center[1] + lane_offset[1] * 0.35 + outgoing_offset[1] * 0.85,
            )
        return self._quadratic_path((self.x, self.y), control, exit_point, steps=28)

    def _column_adjusted_offset(self, offset, road_name):
        spread = (self.column - 1) * 28
        if road_name in ("N", "S"):
            return (offset[0] + spread, offset[1])
        return (offset[0], offset[1] + spread)

    def _column_adjusted_exit(self, point, road_name):
        spread = (self.column - 1) * 28
        if road_name in ("N", "S"):
            return (point[0] + spread, point[1])
        return (point[0], point[1] + spread)

    def _quadratic_path(self, start, control, end, steps):
        points = []
        for index in range(1, steps + 1):
            t = index / steps
            inv = 1 - t
            x = inv * inv * start[0] + 2 * inv * t * control[0] + t * t * end[0]
            y = inv * inv * start[1] + 2 * inv * t * control[1] + t * t * end[1]
            points.append((x, y))
        return points

    def _next_point_towards(self, point, dt, signal_state, obey_yellow=True):
        speed = self.speed
        if obey_yellow and signal_state == SignalState.YELLOW and not self.is_ambulance:
            if self._distance_to(point) < 48:
                return (self.x, self.y)
            speed *= 0.35
        step = speed * dt
        distance = self._distance_to(point)
        if distance <= step or distance == 0:
            return point
        return (
            self.x + (point[0] - self.x) / distance * step,
            self.y + (point[1] - self.y) / distance * step,
        )

    def _move_towards(self, point, dt, signal_state, obey_yellow=True):
        next_point = self._next_point_towards(point, dt, signal_state, obey_yellow)
        moved = math.hypot(next_point[0] - self.x, next_point[1] - self.y)
        if next_point == point:
            self.last_x, self.last_y = self.x, self.y
            self.x, self.y = point
            self.distance_traveled += moved
            return
        self.last_x, self.last_y = self.x, self.y
        self.x, self.y = next_point
        self.distance_traveled += moved

    def _distance_to(self, point):
        return math.hypot(point[0] - self.x, point[1] - self.y)
