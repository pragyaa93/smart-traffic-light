import time
import tkinter as tk

from road import Road
from semaphore_control import IntersectionSemaphore
from traffic_light import SignalState, TrafficController


WIDTH = 980
HEIGHT = 760
CENTER = (WIDTH // 2, HEIGHT // 2)
ROAD_WIDTH = 260
INTERSECTION_SIZE = 250


class SmartTrafficApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Smart Traffic Light System using Semaphore")
        self.root.resizable(False, False)

        self.canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, bg="#2e7d32", highlightthickness=0)
        self.canvas.pack()

        self.geometry = self._build_geometry()
        self.semaphore = IntersectionSemaphore()
        self.controller = TrafficController(["N", "W", "S", "E"], green_time=6, yellow_time=2, red_time=2)
        self.roads = {name: Road(name, self.geometry) for name in ["N", "E", "S", "W"]}
        self.paused = False
        self._build_controls()

        self.last_time = time.time()
        self.running = True
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.controller.start()
        for road in self.roads.values():
            road.start()
        self.animate()

    def _build_controls(self):
        panel = tk.Frame(self.root, bg="#eeeeee")
        panel.pack(fill="x")

        tk.Label(panel, text="Green seconds", bg="#eeeeee").pack(side="left", padx=(12, 4))
        self.green_scale = tk.Scale(
            panel,
            from_=3,
            to=12,
            orient="horizontal",
            length=160,
            showvalue=True,
            command=lambda value: self.controller.set_timings(green_time=value),
        )
        self.green_scale.set(6)
        self.green_scale.pack(side="left")

        tk.Label(panel, text="Yellow seconds", bg="#eeeeee").pack(side="left", padx=(18, 4))
        self.yellow_scale = tk.Scale(
            panel,
            from_=1,
            to=5,
            orient="horizontal",
            length=140,
            showvalue=True,
            command=lambda value: self.controller.set_timings(yellow_time=value),
        )
        self.yellow_scale.set(2)
        self.yellow_scale.pack(side="left")

        tk.Button(panel, text="Spawn Ambulance", command=self._spawn_random_ambulance).pack(side="left", padx=18)
        self.pause_button = tk.Button(panel, text="Pause", command=self._toggle_pause)
        self.pause_button.pack(side="left", padx=(0, 18))

    def _toggle_pause(self):
        self.paused = not self.paused
        self.pause_button.configure(text="Resume" if self.paused else "Pause")
        self.controller.set_paused(self.paused)
        for road in self.roads.values():
            road.set_paused(self.paused)

    def _spawn_random_ambulance(self):
        order = ["N", "E", "S", "W"]
        shortest = min(order, key=lambda name: self.roads[name].queue_length())
        self.roads[shortest].spawn_vehicle(is_ambulance=True)

    def animate(self):
        now = time.time()
        dt = min(0.05, now - self.last_time)
        self.last_time = now

        if not self.paused:
            for road in self.roads.values():
                road.update(dt, self.controller, self.semaphore)

        self.draw()
        if self.running:
            self.root.after(16, self.animate)

    def draw(self):
        self.canvas.delete("all")
        self._draw_roads()
        self._draw_zebra_crossings()
        self._draw_lane_markings()
        self._draw_lights()

        for road in self.roads.values():
            road.draw_vehicles(self.canvas)

        self._draw_hud()

    def on_close(self):
        self.running = False
        self.controller.stop()
        for road in self.roads.values():
            road.stop()
        self.root.destroy()

    def _build_geometry(self):
        cx, cy = CENTER
        # Incoming traffic is kept completely on one side of the white center
        # line. Outgoing traffic exits on the opposite side of that divider.
        offsets = {
            "N": [(-102, 0), (-70, 0), (-38, 0)],
            "S": [(102, 0), (70, 0), (38, 0)],
            "E": [(0, -102), (0, -70), (0, -38)],
            "W": [(0, 102), (0, 70), (0, 38)],
        }
        zebra_edge = 178
        car_half_length = 17
        stop_clearance = 8
        return {
            "center": CENTER,
            "lane_offsets": offsets,
            "outgoing_offsets": {
                "N": (70, 0),
                "S": (-70, 0),
                "E": (0, 70),
                "W": (0, -70),
            },
            "stop_lines": {
                "N": (cx, cy - zebra_edge - car_half_length - stop_clearance),
                "S": (cx, cy + zebra_edge + car_half_length + stop_clearance),
                "E": (cx + zebra_edge + car_half_length + stop_clearance, cy),
                "W": (cx - zebra_edge - car_half_length - stop_clearance, cy),
            },
            "spawns": {
                "N": (cx, -60),
                "S": (cx, HEIGHT + 60),
                "E": (WIDTH + 60, cy),
                "W": (-60, cy),
            },
            "exits": {
                "N": (cx + 70, -80),
                "S": (cx - 70, HEIGHT + 80),
                "E": (WIDTH + 80, cy + 70),
                "W": (-80, cy - 70),
            },
        }

    def _draw_roads(self):
        cx, cy = CENTER
        rw = ROAD_WIDTH
        self.canvas.create_rectangle(cx - rw // 2, 0, cx + rw // 2, HEIGHT, fill="#646464", outline="")
        self.canvas.create_rectangle(0, cy - rw // 2, WIDTH, cy + rw // 2, fill="#646464", outline="")
        self.canvas.create_rectangle(
            cx - INTERSECTION_SIZE // 2,
            cy - INTERSECTION_SIZE // 2,
            cx + INTERSECTION_SIZE // 2,
            cy + INTERSECTION_SIZE // 2,
            fill="#5a5a5a",
            outline="",
        )

    def _draw_lane_markings(self):
        cx, cy = CENTER
        dash = (18, 18)
        self.canvas.create_line(cx, 0, cx, cy - 145, fill="white", width=3, dash=dash)
        self.canvas.create_line(cx, cy + 145, cx, HEIGHT, fill="white", width=3, dash=dash)
        self.canvas.create_line(0, cy, cx - 145, cy, fill="white", width=3, dash=dash)
        self.canvas.create_line(cx + 145, cy, WIDTH, cy, fill="white", width=3, dash=dash)

        for offset in (-86, 86):
            self.canvas.create_line(cx + offset, 0, cx + offset, cy - 150, fill="#dedede", width=1, dash=(10, 14))
            self.canvas.create_line(cx + offset, cy + 150, cx + offset, HEIGHT, fill="#dedede", width=1, dash=(10, 14))
            self.canvas.create_line(0, cy + offset, cx - 150, cy + offset, fill="#dedede", width=1, dash=(10, 14))
            self.canvas.create_line(cx + 150, cy + offset, WIDTH, cy + offset, fill="#dedede", width=1, dash=(10, 14))

    def _draw_zebra_crossings(self):
        cx, cy = CENTER
        for i in range(7):
            x = cx - 105 + i * 35
            self.canvas.create_rectangle(x, cy - 178, x + 18, cy - 158, fill="white", outline="")
            self.canvas.create_rectangle(x, cy + 158, x + 18, cy + 178, fill="white", outline="")
            y = cy - 105 + i * 35
            self.canvas.create_rectangle(cx - 178, y, cx - 158, y + 18, fill="white", outline="")
            self.canvas.create_rectangle(cx + 158, y, cx + 178, y + 18, fill="white", outline="")

    def _draw_lights(self):
        snapshot = self.controller.snapshot()
        cx, cy = CENTER
        # Each light is drawn across the intersection from the incoming cars,
        # like a driver-facing signal in real traffic.
        positions = {
            "N": (cx - 82, cy + 224),
            "S": (cx + 82, cy - 224),
            "E": (cx - 224, cy - 82),
            "W": (cx + 224, cy + 82),
        }
        for name, (x, y) in positions.items():
            state = snapshot["states"][name]
            self.canvas.create_rectangle(x - 18, y - 46, x + 18, y + 46, fill="#202020", outline="#111111", width=2)
            for idx, light in enumerate([SignalState.RED, SignalState.YELLOW, SignalState.GREEN]):
                color = self._light_color(light, state == light)
                radius = 13 if state == light else 10
                cy = y - 28 + idx * 28
                if state == light:
                    self.canvas.create_oval(x - 18, cy - 18, x + 18, cy + 18, fill=color, outline="")
                self.canvas.create_oval(x - radius, cy - radius, x + radius, cy + radius, fill=color, outline="#050505")

    def _draw_hud(self):
        snapshot = self.controller.snapshot()
        active = snapshot["active_road"]
        priority = "AMBULANCE PRIORITY" if snapshot["priority"] else "ROUND ROBIN"
        if self.paused:
            priority = "PAUSED"
        holder = self.semaphore.holder or "free"
        timer = f"{snapshot['remaining']}s"
        text = f"Mode: {priority}   Green: {active}   Timer: {timer}   Intersection semaphore: {holder}"
        self.canvas.create_rectangle(14, 12, 650, 74, fill="#f7f7f2", outline="#1b1b1b")
        self.canvas.create_text(28, 29, anchor="w", text=text, fill="#111111", font=("Consolas", 10, "bold"))

        queues = "   ".join(f"{name}:{self.roads[name].queue_length()}" for name in ["N", "E", "S", "W"])
        self.canvas.create_text(28, 56, anchor="w", text=f"Queues -> {queues}", fill="#111111", font=("Consolas", 10))

    def _light_color(self, light, active):
        palette = {
            SignalState.RED: ("#ff1744", "#4a1118"),
            SignalState.YELLOW: ("#ffeb3b", "#5a5010"),
            SignalState.GREEN: ("#00e676", "#0f4d2b"),
        }
        return palette[light][0 if active else 1]


def main():
    root = tk.Tk()
    SmartTrafficApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
