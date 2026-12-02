import math

from rclpy.action import ActionClient
from nav2_msgs.action import NavigateThroughPoses
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped

from narel_planner.core.semantic_action_plan import ActionStatus
from narel_planner.core.execution_feedback import ExecutionFeedbackManager, FailureReason
from narel_planner.core.replanning import ReplanningPolicy, ReplanningDecision

class SapExecutor:
    def __init__(self, node, room_data, on_state_changed=None, on_history_event=None, on_replanning_event=None,
                 max_retries=2, retry_delay_seconds=2.0):
        self.node = node
        self.room_data = room_data
        self.on_state_changed = on_state_changed
        self.on_history_event = on_history_event
        self.on_replanning_event = on_replanning_event

        self.current_action = None
        self.pending_actions = []

        self._goal_handle = None

        self._goal_in_flight = False
        self._retry_timer = None

        self.nav_client = ActionClient(node, NavigateThroughPoses, 'navigate_through_poses')

        self.feedback_manager = ExecutionFeedbackManager()
        self.replanning_policy = ReplanningPolicy(max_retries=max_retries, retry_delay_seconds=retry_delay_seconds)

    @property
    def full_plan(self):
        plan = []
        if self.current_action is not None:
            plan.append(self.current_action)
        plan.extend(self.pending_actions)
        return plan

    def enqueue(self, actions, discard):
        if discard:
            if self.current_action is not None:
                self.current_action.status = ActionStatus.FAILED
                self._notify_history(f"descartada -> {self.current_action.target}")
                self._goal_handle = None
                self._goal_in_flight = False
                self.current_action = None
            self.pending_actions = list(actions)
        else:
            self.pending_actions = list(actions) + self.pending_actions
            if self.current_action is not None:
                self._goal_handle = None
                self._goal_in_flight = False
                self.current_action.status = ActionStatus.PENDING
                self.pending_actions.append(self.current_action)
                self._notify_history(f"interrumpida y guardada para retomar -> {self.current_action.target}")
                self.current_action = None

        self._send_next_action()
        self._notify_state_changed()

    def _send_next_action(self):
        if self._goal_handle is not None or self._goal_in_flight or self._retry_timer is not None:
            return

        if not self.pending_actions:
            self.node.get_logger().info("Cola vacia: la silla ha llegado a su destino final.")
            self.current_action = None
            return

        next_action = self.pending_actions.pop(0)
        next_action.status = ActionStatus.IN_PROGRESS
        self.current_action = next_action
        self._goal_in_flight = True
        self.node.get_logger().info(f"Accion activa (Gk): {next_action.target}.")
        self._send_nav2_goal(next_action)

    def _send_nav2_goal(self, action):
        self.node.get_logger().info("Esperando al servidor de accion 'NavigateThroughPoses'...")
        self.nav_client.wait_for_server()

        x, y, theta = self.room_data[action.target]

        goal_msg = NavigateThroughPoses.Goal()
        pose = PoseStamped()
        pose.header.frame_id = 'map'
        pose.header.stamp = self.node.get_clock().now().to_msg()
        pose.pose.position.x = float(x)
        pose.pose.position.y = float(y)
        pose.pose.position.z = 0.0

        yaw_rad = math.radians(theta)
        pose.pose.orientation.z = math.sin(yaw_rad / 2.0)
        pose.pose.orientation.w = math.cos(yaw_rad / 2.0)

        goal_msg.poses.append(pose)

        self.node.get_logger().info(
            f"Enviando destino a Nav2: {action.target}. Quedan en cola (Pk): {len(self.pending_actions)}."
        )
        send_goal_future = self.nav_client.send_goal_async(goal_msg)
        send_goal_future.add_done_callback(self._goal_response_callback)

    def _goal_response_callback(self, future):
        self._goal_in_flight = False
        goal_handle = future.result()

        if not goal_handle.accepted:
            rejected_name = self.current_action.target if self.current_action is not None else "desconocido"
            self.node.get_logger().error(f"La meta fue rechazada por Nav2: {rejected_name}.")
            self._handle_action_failure(FailureReason.REJECTED_BY_NAV2)
            return

        self.node.get_logger().info('Meta aceptada por Nav2. Robot en movimiento.')
        self._goal_handle = goal_handle
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(
            lambda f, gh=goal_handle: self._reached_goal_callback(f, gh)
        )

    def _reached_goal_callback(self, future, goal_handle):
        if goal_handle is not self._goal_handle:

            self.node.get_logger().info("Resultado tardio de una accion ya sustituida; se ignora.")
            return

        status = future.result().status
        reached_name = self.current_action.target if self.current_action is not None else "desconocido"

        if status == GoalStatus.STATUS_SUCCEEDED:
            self.node.get_logger().info(f"Destino alcanzado: {reached_name}.")
            if self.current_action is not None:
                self.current_action.status = ActionStatus.COMPLETED
                self.feedback_manager.record_success(self.current_action)
            self._notify_history(f"completado -> {reached_name}")
            self.current_action = None
            self._goal_handle = None
            self._send_next_action()
            self._notify_state_changed()
            return

        self.node.get_logger().warn(f"El objetivo a '{reached_name}' termino sin exito (status={status}).")
        self._handle_action_failure(FailureReason.NOT_REACHED)

    def _handle_action_failure(self, reason):
        action = self.current_action
        if action is None:
            self._send_next_action()
            self._notify_state_changed()
            return

        outcome = self.feedback_manager.record_failure(action, reason)
        decision = self.replanning_policy.decide(outcome)

        self.current_action = None
        self._goal_handle = None

        if decision == ReplanningDecision.RETRY:
            action.retry_count += 1
            action.status = ActionStatus.PENDING
            self.pending_actions.insert(0, action)
            self._notify_history(
                f"reintento {action.retry_count}/{self.replanning_policy.max_retries} en "
                f"{self.replanning_policy.retry_delay_seconds}s ({reason.value}) -> {action.target}"
            )
            self._notify_replanning_event(outcome, decision)
            self._notify_state_changed()
            self._schedule_retry()
            return

        action.status = ActionStatus.FAILED
        self._notify_history(
            f"fallo definitivo tras {action.retry_count} reintento(s) ({reason.value}) -> {action.target}"
        )
        self._notify_replanning_event(outcome, decision)
        self._send_next_action()
        self._notify_state_changed()

    def _schedule_retry(self):
        def fire():
            self._retry_timer.cancel()
            self._retry_timer = None
            self._send_next_action()
            self._notify_state_changed()
        self._retry_timer = self.node.create_timer(self.replanning_policy.retry_delay_seconds, fire)

    def _notify_replanning_event(self, outcome, decision):
        if self.on_replanning_event is not None:
            event = {
                **outcome.to_dict(),
                "decision": decision.value,
                "retry_count": outcome.action.retry_count,
                "max_retries": self.replanning_policy.max_retries,
            }
            self.on_replanning_event(event)

    def _notify_history(self, text):
        if self.on_history_event is not None:
            self.on_history_event(text)

    def _notify_state_changed(self):
        if self.on_state_changed is not None:
            self.on_state_changed()
