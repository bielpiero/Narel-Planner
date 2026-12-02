import json
import numpy as np

AVOID_COST = 254
SLOW_COST = 130

def _meters_to_indices(x, y, offset_x, offset_y, resolution):
    col = int((x + offset_x) / resolution)
    row = int((y + offset_y) / resolution)
    return row, col

def load_cost_library(cost_path):
    try:
        with open(cost_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error reading the cost library: {e}")
        return {}

def complex_cost_injection(environment_data, cost_library, debug_plot=False):
    resolution = 0.1

    min_x, min_y = float('inf'), float('inf')
    max_x, max_y = float('-inf'), float('-inf')

    for room in environment_data.get('rooms', []):
        rx = room['position_x']
        ry = room['position_y']
        rw = room['width']
        rh = room['height']

        if rx < min_x: min_x = rx
        if ry < min_y: min_y = ry
        if (rx + rw) > max_x: max_x = (rx + rw)
        if (ry + rh) > max_y: max_y = (ry + rh)

    margin = 1.0
    min_x -= margin
    min_y -= margin
    max_x += margin
    max_y += margin

    width_m = max_x - min_x
    height_m = max_y - min_y

    offset_x = -min_x
    offset_y = -min_y

    rows = int(height_m / resolution)
    cols = int(width_m / resolution)
    costmap = np.zeros((rows, cols), dtype=np.uint8)

    def meters_to_indices(x, y):
        return _meters_to_indices(x, y, offset_x, offset_y, resolution)

    for room in environment_data.get('rooms', []):
        rx = room['position_x']
        ry = room['position_y']
        rw = room['width']
        rh = room['height']

        r_bottom, c_left = meters_to_indices(rx, ry)
        r_top, c_right = meters_to_indices(rx + rw, ry + rh)

        costmap[r_bottom:r_top, c_left] = 254
        costmap[r_bottom:r_top, c_right-1] = 254
        costmap[r_bottom, c_left:c_right] = 254
        costmap[r_top-1, c_left:c_right] = 254

    rooms_dict = {room['name']: room for room in environment_data.get('rooms', [])}

    for conn in environment_data.get('connections', []):
        if conn['origin_room'] in rooms_dict:
            room = rooms_dict[conn['origin_room']]
            rx = room['position_x']
            ry = room['position_y']

            w_pos = conn['wall_position']
            w_offset = conn['wall_offset']
            w_width = conn['width']

            if w_pos == 'north':
                hole_start_r, hole_start_c = meters_to_indices(rx + w_offset, ry + room['height'])
                _, hole_end_c = meters_to_indices(rx + w_offset + w_width, ry + room['height'])
                costmap[hole_start_r-1:hole_start_r+1, hole_start_c:hole_end_c] = 0

            elif w_pos == 'south':
                hole_start_r, hole_start_c = meters_to_indices(rx + w_offset, ry)
                _, hole_end_c = meters_to_indices(rx + w_offset + w_width, ry)
                costmap[hole_start_r-1:hole_start_r+1, hole_start_c:hole_end_c] = 0

            elif w_pos == 'east':
                hole_start_r, hole_start_c = meters_to_indices(rx + room['width'], ry + w_offset)
                hole_end_r, _ = meters_to_indices(rx + room['width'], ry + w_offset + w_width)
                costmap[hole_start_r:hole_end_r, hole_start_c-1:hole_start_c+1] = 0

            elif w_pos == 'west':
                hole_start_r, hole_start_c = meters_to_indices(rx, ry + w_offset)
                hole_end_r, _ = meters_to_indices(rx, ry + w_offset + w_width)
                costmap[hole_start_r:hole_end_r, hole_start_c-1:hole_start_c+1] = 0

    for room in environment_data.get('rooms', []):
        for obj in room.get('objects', []):
            obj_class = obj["object_class"]
            cost = cost_library.get(obj_class, 254)
            print(f"Injecting '{obj_class}' with cost: {cost}")

            ox = obj["position_x"]
            oy = obj["position_y"]
            ow = obj["width"]
            oh = obj["height"]

            obj_r_bottom, obj_c_left = meters_to_indices(ox - ow/2, oy - oh/2)
            obj_r_top, obj_c_right = meters_to_indices(ox + ow/2, oy + oh/2)

            costmap[obj_r_bottom:obj_r_top, obj_c_left:obj_c_right] = cost

    if debug_plot:
        import matplotlib.pyplot as plt
        from narel_planner.paths import results_dir
        image_dir = results_dir() / "images"
        image_dir.mkdir(parents=True, exist_ok=True)
        fig, ax = plt.subplots()
        im = ax.imshow(costmap, origin='lower', cmap='hot', extent=[min_x, max_x, min_y, max_y])
        ax.set_xlabel("Meters (real X)")
        ax.set_ylabel("Meters (real Y)")
        fig.colorbar(im, ax=ax, label="Cost value")
        ax.set_title("Generated Cost Map (Automatic Bounding Box)")
        fig.savefig(image_dir / "cost_map.png")
        plt.close(fig)
        print(f"\nImage generated: Bounding Box from ({min_x:.2f}, {min_y:.2f}) of {width_m:.2f}x{height_m:.2f} meters.")

    return costmap, width_m, height_m, min_x, min_y

def apply_semantic_overlay(base_costmap, environment_data, min_x, min_y, resolution, constraints, preferences):

    costmap = base_costmap.copy()
    offset_x = -min_x
    offset_y = -min_y

    rooms_by_name = {room['name'].lower(): room for room in environment_data.get('rooms', [])}

    def paint_zone(room_name, cost_value):
        room = rooms_by_name.get(room_name)
        if room is None:
            return
        r_bottom, c_left = _meters_to_indices(room['position_x'], room['position_y'], offset_x, offset_y, resolution)
        r_top, c_right = _meters_to_indices(room['position_x'] + room['width'], room['position_y'] + room['height'], offset_x, offset_y, resolution)
        zone = costmap[r_bottom:r_top, c_left:c_right]
        costmap[r_bottom:r_top, c_left:c_right] = np.maximum(zone, cost_value)

    for constraint in constraints:
        paint_zone(constraint['target'], AVOID_COST)

    for preference in preferences:
        paint_zone(preference['target'], SLOW_COST)

    return costmap
