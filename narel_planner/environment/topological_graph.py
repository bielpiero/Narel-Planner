import heapq
import math


class SemanticEnvironment:
    def __init__(self, data, radius=0.25, clearance=0.05, resolution=0.1):
        self.radius = float(radius)
        self.clearance = float(clearance)
        self.resolution = float(resolution)
        if not all(math.isfinite(v) for v in (self.radius, self.clearance, self.resolution)) or self.radius <= 0 or self.clearance < 0 or self.resolution <= 0:
            raise ValueError('Invalid robot geometry')
        self.margin = self.radius + self.clearance
        self.rooms = {}
        for room in data['rooms']:
            name = room['name'].strip().casefold()
            if not name or name in self.rooms:
                raise ValueError('Empty or duplicate room name')
            for item in [room, *room.get('objects', [])]:
                values = [float(item[k]) for k in ('position_x', 'position_y', 'width', 'height')]
                if not all(map(math.isfinite, values)) or min(values[2:]) <= 0:
                    raise ValueError('Invalid rectangle geometry')
                if float(item.get('orientation', 0)) != 0:
                    raise ValueError('Only axis-aligned rectangles are supported')
                if item is not room and item.get('shape', 'rectangle') != 'rectangle':
                    raise ValueError('Only rectangular objects are supported')
            self.rooms[name] = room
        if not self.rooms:
            raise ValueError('Empty environment')
        self.edges = {name: set() for name in self.rooms}
        for edge in data.get('connections', []):
            a, b = (self.resolve(edge[k]) for k in ('origin_room', 'destination_room'))
            width = float(edge['width'])
            if not math.isfinite(width) or width <= 0 or a == b:
                raise ValueError('Invalid connection')
            if width >= 2 * self.margin:
                self.edges[a].add(b)
                self.edges[b].add(a)
        for edge in data.get('blocked_connections', []):
            a, b = (self.resolve(edge[k]) for k in ('origin_room', 'destination_room'))
            self.edges[a].discard(b)
            self.edges[b].discard(a)

    def resolve(self, name):
        if not isinstance(name, str) or name.strip().casefold() not in self.rooms:
            raise ValueError(f'Unknown room: {name}')
        return name.strip().casefold()

    def route(self, start, target, avoid=(), prefer=()):
        start, target = self.resolve(start), self.resolve(target)
        if start in avoid or target in avoid:
            return None
        queue = [(0, (start,))]
        visited = set()
        while queue:
            cost, path = heapq.heappop(queue)
            node = path[-1]
            if node in visited:
                continue
            visited.add(node)
            if node == target:
                return list(path)
            for neighbor in sorted(self.edges[node] - set(avoid) - visited):
                heapq.heappush(queue, (cost + (1 if neighbor in prefer else 2), (*path, neighbor)))
        return None
