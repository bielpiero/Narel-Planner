import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist, TransformStamped
from sensor_msgs.msg import LaserScan
from tf2_ros import TransformBroadcaster
import math

class WheelchairSimulator(Node):
    def __init__(self):
        super().__init__('wheelchair_simulator')

        self.x = 0.0
        self.y = 0.0
        self.theta = 0.0

        self.vx = 0.0
        self.wz = 0.0

        self.last_time = self.get_clock().now()

        self.create_subscription(Twist, '/cmd_vel_monitor_out', self.cmd_vel_callback, 10)

        self.tf_broadcaster = TransformBroadcaster(self)

        self.create_timer(0.02, self.update_pose)

        self.scan_publisher = self.create_publisher(LaserScan, '/scan_fantasma', 10)
        self.create_timer(0.1, self.publish_fake_scan)

        self.get_logger().info("Wheelchair simulator started. Waiting for commands on /cmd_vel_monitor_out...")

    def cmd_vel_callback(self, msg):
        self.vx = msg.linear.x
        self.wz = msg.angular.z

    def publish_fake_scan(self):
        scan = LaserScan()
        scan.header.stamp = self.get_clock().now().to_msg()
        scan.header.frame_id = 'base_link'

        scan.angle_min = -math.pi
        scan.angle_max = math.pi
        scan.angle_increment = math.pi / 180.0
        scan.time_increment = 0.0
        scan.scan_time = 0.1
        scan.range_min = 0.05
        scan.range_max = 10.0

        num_points = int(round((scan.angle_max - scan.angle_min) / scan.angle_increment))

        scan.ranges = [float('inf')] * num_points

        self.scan_publisher.publish(scan)

    def update_pose(self):
        now = self.get_clock().now()
        dt = (now - self.last_time).nanoseconds / 1e9
        self.last_time = now

        self.x += self.vx * math.cos(self.theta) * dt
        self.y += self.vx * math.sin(self.theta) * dt
        self.theta += self.wz * dt

        t = TransformStamped()
        t.header.stamp = now.to_msg()
        t.header.frame_id = 'odom'
        t.child_frame_id = 'base_link'
        t.transform.translation.x = self.x
        t.transform.translation.y = self.y
        t.transform.translation.z = 0.0
        t.transform.rotation.z = math.sin(self.theta / 2.0)
        t.transform.rotation.w = math.cos(self.theta / 2.0)

        self.tf_broadcaster.sendTransform(t)

def main(args=None):
    rclpy.init(args=args)
    node = WheelchairSimulator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
