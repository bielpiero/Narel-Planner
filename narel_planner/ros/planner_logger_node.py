import json
import rclpy
from narel_planner.experiments.planner_logger import PlannerLogger
from narel_planner.paths import results_dir
from rclpy.node import Node
from std_msgs.msg import String

class PlannerLoggerNode(Node):
    def __init__(self):
        super().__init__('planner_logger_node')

        self.declare_parameter('scenario_name', 'run')
        scenario_name = self.get_parameter('scenario_name').get_parameter_value().string_value

        output_dir = results_dir() / 'logs'
        self.logger = PlannerLogger(output_dir=output_dir, scenario_name=scenario_name)

        self.get_logger().info(f"Starting the Planner Logger Node (scenario='{scenario_name}', output='{output_dir}')...")

        self.create_subscription(String, '/planning_events', self._on_planning_event, 10)
        self.create_subscription(String, '/cognitive_state', self._on_cognitive_state, 10)
        self.create_subscription(String, '/replanning_events', self._on_replanning_event, 10)
        self.create_subscription(String, '/active_constraints', self._on_active_constraints, 10)

        self.create_timer(30.0, self.logger.check_timeouts)

        self.get_logger().info("Planner Logger ready! Listening for /planning_events, /cognitive_state and /replanning_events...")

    def _on_planning_event(self, msg):
        self.logger.on_planning_event(json.loads(msg.data))

    def _on_cognitive_state(self, msg):
        self.logger.on_cognitive_state(json.loads(msg.data))

    def _on_replanning_event(self, msg):
        self.logger.on_replanning_event(json.loads(msg.data))

    def _on_active_constraints(self, msg):
        self.logger.on_active_constraints(json.loads(msg.data))

def main(args=None):
    rclpy.init(args=args)
    node = PlannerLoggerNode()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down the Planner Logger...")
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
