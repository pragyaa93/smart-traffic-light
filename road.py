import random
import threading
import time

from vehicle import DIRECTIONS, Vehicle


class Road(threading.Thread):
    """A road behaves like a process/thread producing vehicles.

    Vehicles are added under a lock so the Tkinter animation loop and this
    producer thread never mutate the queue at the same time.
    """

    def __init__(self, name, geometry, spawn_interval=(1.1, 2.8), ambulance_chance=0.08):
        super().__init__(daemon=True)
        self.name = name
        self.geometry = geometry
        self.spawn_interval = spawn_interval
        self.ambulance_chance = ambulance_chance
        self.vehicles = []
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._slot_counter = 0
        self.columns = 3

    def run(self):
        while not self._stop_event.is_set():
            time.sleep(random.uniform(*self.spawn_interval))
            if self._pause_event.is_set():
                continue
            self.spawn_vehicle()

    def stop(self):
        self._stop_event.set()

    def set_paused(self, paused):
        if paused:
            self._pause_event.set()
        else:
            self._pause_event.clear()

    def spawn_vehicle(self, is_ambulance=None):
        with self._lock:
            if len([v for v in self.vehicles if not v.finished and not v.path]) >= 18:
                return None
            ambulance = random.random() < self.ambulance_chance if is_ambulance is None else is_ambulance
            column, row = self._next_slot()
            vehicle = Vehicle(self.name, column, row, ambulance)
            vehicle.configure_start(self._start_point(column, row), self._slot_point(column, row))
            self.vehicles.append(vehicle)
            return vehicle

    def update(self, dt, controller, semaphore):
        with self._lock:
            self._promote_ambulances()
            self._compact_waiting_slots()
            for vehicle in list(self.vehicles):
                if not vehicle.path:
                    vehicle.update_queue_target(self._slot_point(vehicle.column, vehicle.row))
                vehicle.move(dt, self, controller, semaphore, self.geometry)
            self.vehicles = [v for v in self.vehicles if not v.finished]
            if semaphore.holder == self.name and not any(v.path and not v.finished for v in self.vehicles):
                semaphore.force_release(self.name)

    def draw_vehicles(self, canvas):
        with self._lock:
            for vehicle in self.vehicles:
                vehicle.draw(canvas)

    def queue_length(self):
        with self._lock:
            return len([v for v in self.vehicles if not v.finished and not v.path])

    def release_queue_slot(self, vehicle):
        vehicle.row = -1

    def can_move_to(self, vehicle, next_point):
        if vehicle.is_ambulance:
            return True
        for other in self.vehicles:
            if other is vehicle or other.finished:
                continue
            if self._too_close_ahead(vehicle, other, next_point):
                return False
        return True

    def can_depart(self, vehicle):
        nearest_gap = None
        vehicle_progress = self._progress(vehicle)
        for other in self.vehicles:
            if other is vehicle or other.finished or other.column != vehicle.column:
                continue
            gap = self._progress(other) - vehicle_progress
            if gap > 0 and (nearest_gap is None or gap < nearest_gap):
                nearest_gap = gap
        return nearest_gap is None or nearest_gap >= 78

    def _progress(self, vehicle):
        direction = DIRECTIONS[self.name]
        return vehicle.x * direction.dx + vehicle.y * direction.dy

    def _too_close_ahead(self, vehicle, other, next_point):
        if vehicle.path and other.path:
            if vehicle.route_key != other.route_key:
                return False
            if other.path_index < vehicle.path_index:
                return False
            if abs(vehicle.path_index - other.path_index) > 5:
                return False
            distance = ((next_point[0] - other.x) ** 2 + (next_point[1] - other.y) ** 2) ** 0.5
            return distance < 46

        if not vehicle.path and not other.path:
            if vehicle.column != other.column:
                return False
            return 0 < self._progress(other) - self._project_progress(next_point) < 44

        if vehicle.path and not other.path:
            return False

        return False

    def _project_progress(self, point):
        direction = DIRECTIONS[self.name]
        return point[0] * direction.dx + point[1] * direction.dy

    def is_at_intersection_entry(self, vehicle):
        center = self.geometry["center"]
        entry_distance = 58
        direction = DIRECTIONS[self.name]
        if direction.dx:
            return abs(vehicle.x - (center[0] - direction.dx * entry_distance)) < 16
        return abs(vehicle.y - (center[1] - direction.dy * entry_distance)) < 16

    def _next_slot(self):
        active = {(v.column, v.row) for v in self.vehicles if not v.finished and not v.path and v.row >= 0}
        row = 0
        while True:
            for column in range(self.columns):
                if (column, row) not in active:
                    return column, row
            row += 1

    def _compact_waiting_slots(self):
        waiting = [v for v in self.vehicles if not v.finished and not v.path]
        for column in range(self.columns):
            column_vehicles = [v for v in waiting if v.column == column]
            column_vehicles.sort(key=lambda v: v.row)
            for row, vehicle in enumerate(column_vehicles):
                vehicle.row = row

    def _promote_ambulances(self):
        waiting = [v for v in self.vehicles if v.is_ambulance and not v.finished and not v.path]
        for ambulance in waiting:
            ambulance.row = -1

    def _slot_point(self, column, row):
        base = self.geometry["stop_lines"][self.name]
        direction = DIRECTIONS[self.name]
        lane_offset = self.geometry["lane_offsets"][self.name][column]
        spacing = 50
        return (
            base[0] + lane_offset[0] - direction.dx * row * spacing,
            base[1] + lane_offset[1] - direction.dy * row * spacing,
        )

    def _start_point(self, column, row):
        spawn = self.geometry["spawns"][self.name]
        direction = DIRECTIONS[self.name]
        lane_offset = self.geometry["lane_offsets"][self.name][column]
        extra = row * 52 + random.randint(0, 20)
        return (
            spawn[0] + lane_offset[0] - direction.dx * extra,
            spawn[1] + lane_offset[1] - direction.dy * extra,
        )
