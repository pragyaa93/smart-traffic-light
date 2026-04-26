import threading


class IntersectionSemaphore:
    """Semaphore wrapper for the intersection critical section.

    The intersection is the OS-style critical section. A green road acquires
    the semaphore once, then several cars from that same road can move as a
    platoon. Roads still cannot mix inside the intersection.
    """

    def __init__(self):
        self._semaphore = threading.Semaphore(1)
        self._holder = None
        self._active_count = 0
        self._lock = threading.Lock()

    def try_enter(self, road_name):
        with self._lock:
            if self._holder == road_name:
                self._active_count += 1
                return True

        acquired = self._semaphore.acquire(blocking=False)
        if not acquired:
            return False

        with self._lock:
            self._holder = road_name
            self._active_count = 1
        return True

    def leave(self, road_name):
        release = False
        with self._lock:
            if self._holder != road_name:
                return
            self._active_count -= 1
            if self._active_count <= 0:
                self._active_count = 0
                self._holder = None
                release = True
        if release:
            self._semaphore.release()

    def force_release(self, road_name):
        with self._lock:
            if self._holder != road_name:
                return
            self._holder = None
            self._active_count = 0
        self._semaphore.release()

    @property
    def holder(self):
        with self._lock:
            return self._holder
