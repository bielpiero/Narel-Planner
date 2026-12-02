import rclpy
from rclpy.node import Node
from nav_msgs.msg import OccupancyGrid, MapMetaData
from std_msgs.msg import Header, String
from rclpy.qos import QoSProfile, QoSDurabilityPolicy, QoSReliabilityPolicy
import json
from narel_planner.paths import config_dir
import numpy as np

from narel_planner.environment.read_environment_json import load_environment_json
from narel_planner.environment.cost_module import load_cost_library, complex_cost_injection, apply_semantic_overlay

class CostInjectionNode(Node):
    def __init__(self):
        super().__init__('cost_injection_node')

        qos_profile = QoSProfile(
            depth=1,
            durability=QoSDurabilityPolicy.TRANSIENT_LOCAL,
            reliability=QoSReliabilityPolicy.RELIABLE
        )

        self.publisher_ = self.create_publisher(OccupancyGrid, '/mapa_de_costes', qos_profile)

        timer_period = 2.0
        self.timer = self.create_timer(timer_period, self.publish_map)

        self.constraints_subscriber = self.create_subscription(String, '/active_constraints', self.constraints_callback, 10)

        self.get_logger().info('Starting cost injection')
        self.resolution = 0.1
        self.cost_library = load_cost_library(str(config_dir() / 'costes_preestablecidos.json'))

        self.detected_objects = load_environment_json(config_dir() / 'ejemplo_natalia.json')

        self.base_costmap = None
        if self.detected_objects and self.cost_library:

            self.base_costmap, self.map_w, self.map_h, self.origin_x, self.origin_y = complex_cost_injection(self.detected_objects, self.cost_library)
            self.get_logger().info('Matrix successfully generated. Starting publication')
        else:
            self.get_logger().error('Missing data. Check the JSON files.')

    def publish_map(self):
        if self.base_costmap is None:
            return

        self.publish_costmap(self.base_costmap)

        self.timer.cancel()

    def constraints_callback(self, msg):
        if self.base_costmap is None:
            return

        try:
            data = json.loads(msg.data)
        except Exception as e:
            self.get_logger().error(f"Invalid /active_constraints payload: {e}")
            return

        constraints = data.get('restricciones', [])
        preferences = data.get('preferencias', [])

        updated_costmap = apply_semantic_overlay(
            self.base_costmap, self.detected_objects, self.origin_x, self.origin_y, self.resolution, constraints, preferences
        )
        self.get_logger().info(
            f"Recalculando mapa de costes: {len(constraints)} restriccion(es), {len(preferences)} preferencia(s) activas."
        )
        self.publish_costmap(updated_costmap)

    def publish_costmap(self, costmap):
        msg = OccupancyGrid()

        msg.header = Header()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'map'

        msg.info = MapMetaData()
        msg.info.resolution = self.resolution

        msg.info.width = int(self.map_w / msg.info.resolution)
        msg.info.height = int(self.map_h / msg.info.resolution)

        msg.info.origin.position.x = float(self.origin_x)
        msg.info.origin.position.y = float(self.origin_y)
        msg.info.origin.position.z = 0.0

        data = costmap.astype(np.int16)
        output = np.empty_like(data)

        output[data == 0] = 0
        output[data == 254] = 100
        output[data == 253] = 99

        mask = (data > 0) & (data < 253)
        output[mask] = np.clip(
            np.round(data[mask] * 98.0 / 252.0).astype(np.int16),
            1, 98
        )

        msg.data = output.flatten().tolist()
        self.publisher_.publish(msg)
        self.get_logger().info('Publishing cost map')

def main(args=None):
    rclpy.init(args=args)

    node = CostInjectionNode()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('Shutting down the injection node')
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
