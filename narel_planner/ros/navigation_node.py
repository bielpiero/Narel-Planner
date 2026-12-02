import rclpy
from rclpy.node import Node
import json
import requests
import time
from narel_planner.paths import config_dir

from std_msgs.msg import String

from narel_planner.ros.sap_executor import SapExecutor
from narel_planner.core.semantic_grounding import ground

class SemanticNavigator(Node):
    def __init__(self):
        super().__init__('semantic_navigator_node')

        self.get_logger().info("Starting the Semantic Navigation Node...")

        self.interaction_history = []
        self.active_constraints = []
        self.active_preferences = []

        self.costmap_sync_delay_seconds = 1.0
        self._pending_command_timer = None

        self.discard_keywords = ["stay", "only", "cancel", "forget", "discard", "do not go", "don't go", "quedate", "quédate", "solo", "solamente", "unicamente", "únicamente",
                                 "cancela", "olvida", "anula", "descarta", "ya no", "no vayas"]

        self.removal_keywords = ["stop avoiding", "you can go through", "allow again", "remove the constraint", "remove the preference", "no need to slow down", "deja de evitar", "ya puedes pasar por", "vuelve a permitir",
                                 "quita la restricción de", "quita la restriccion de",
                                 "ya no hace falta ir despacio por", "quita la preferencia de"]

        self.map_filepath = config_dir() / 'maps' / 'simple_map.json'
        self.room_data = self.load_map_data(self.map_filepath)
        self.room_aliases = {"cocina": "kitchen", "pasillo izquierdo": "left corridor", "pasillo derecho": "right corridor", "salon": "living room", "salón": "living room"}

        self.ollama_url = "http://localhost:11434/api/generate"
        self.llm_model = "phi3"

        self.cognitive_state_publisher = self.create_publisher(String, '/cognitive_state', 10)

        self.sap_publisher = self.create_publisher(String, '/semantic_action_plan', 10)

        self.constraints_publisher = self.create_publisher(String, '/active_constraints', 10)

        self.replanning_events_publisher = self.create_publisher(String, '/replanning_events', 10)

        self.planning_events_publisher = self.create_publisher(String, '/planning_events', 10)

        self.clarification_publisher = self.create_publisher(String, '/clarification_request', 10)

        self.sap_executor = SapExecutor(
            self,
            self.room_data,
            on_state_changed=self.publish_state,
            on_history_event=self.interaction_history.append,
            on_replanning_event=self.publish_replanning_event,
        )

        self.command_subscriber = self.create_subscription(
            String,
            '/user_command',
            self.command_callback,
            10
        )

        self._interaction_counter = 0
        self._last_llm_directives = None
        self._last_llm_latency_seconds = None
        self._original_extract_llm_directives = self.extract_llm_directives
        self.extract_llm_directives = self._timed_extract_llm_directives

        self.get_logger().info("Semantic Navigator ready! Waiting for commands on /user_command...")

    def _find_free_point(self, room, furniture, margin=0.30):

        rx, ry = room['position_x'], room['position_y']
        rw, rh = room['width'], room['height']

        cx = rx + rw / 2.0
        cy = ry + rh / 2.0

        def is_occupied(px, py):
            for m in furniture:
                mx, my = m['position_x'], m['position_y']
                mw, mh = m['width'], m['height']

                x0, x1 = mx - mw/2 - margin, mx + mw/2 + margin
                y0, y1 = my - mh/2 - margin, my + mh/2 + margin
                if x0 <= px <= x1 and y0 <= py <= y1:
                    return True
            return False

        if not is_occupied(cx, cy):
            return cx, cy

        import math
        step = 0.25
        max_radius = max(rw, rh)
        r = step
        while r <= max_radius:
            for angle_degrees in range(0, 360, 45):
                ang = math.radians(angle_degrees)
                px = cx + r * math.cos(ang)
                py = cy + r * math.sin(ang)

                inside_room = (rx + margin <= px <= rx + rw - margin) and (ry + margin <= py <= ry + rh - margin)
                if inside_room and not is_occupied(px, py):
                    return px, py
            r += step

        self.get_logger().warn(f"No free point found in '{room['name']}'; using the geometric center.")
        return cx, cy

    def load_map_data(self, filepath):
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)

            room_centers = {}
            for room in data.get('rooms', []):
                name = room['name'].lower()

                furniture = room.get('objects', [])

                center_x, center_y = self._find_free_point(room, furniture)

                orientation = room.get('orientation', 0)

                room_centers[name] = (center_x, center_y, orientation)

            self.get_logger().info(f"Loaded {len(room_centers)} rooms from the map.")
            return room_centers

        except Exception as e:
            self.get_logger().error(f"Failed to load the map JSON: {e}")
            return {}

    def extract_llm_directives(self, user_text):

        available_rooms = list(self.room_data.keys())

        system_prompt = (
            "You are a strict data parser for a robot. Classify the user command into three separate lists. "
            f"ALLOWED ROOM NAMES: {available_rooms}. "
            "1. Destinations: rooms to visit, in chronological order. Exclude explicitly cancelled destinations. "
            "If no room is explicitly mentioned, leave destinations empty. Never invent or assume destinations. "
            "2. Constraints: rooms the user wants to avoid. "
            "3. Preferences: rooms where the user wants reduced speed. "
            "Use the exact allowed room names, even if the command is in another language. Ignore objects and unknown rooms. "
            "A room may occur in multiple lists if justified by the command. "
            'Return only JSON: {"destinations": [], "constraints": [], "preferences": []}.'
        )

        payload = {
            "model": self.llm_model,
            "prompt": f"User command: '{user_text}'\n\nExpected output:",
            "system": system_prompt,
            "stream": False,
            "format": "json",

            "keep_alive": "30m"
        }

        empty_directives = {"destinations": [], "constraints": [], "preferences": []}

        self.get_logger().info(f"Asking the LLM to process: '{user_text}'... (may take longer if Nav2 or RViz are using the CPU)")

        try:

            response = requests.post(self.ollama_url, json=payload, timeout=120.0)
            response.raise_for_status()

            result_text = response.json().get("response", "{}")
            parsed_json = json.loads(result_text)

            directives = {
                "destinations": self._extract_directive_list(parsed_json, ("destin",)),
                "constraints": self._extract_directive_list(parsed_json, ("constraint", "restric", "avoid", "evit")),
                "preferences": self._extract_directive_list(parsed_json, ("prefer", "slow", "despacio", "lent")),
            }

            self.get_logger().info(f"LLM directives -> destinations: {directives['destinations']}, constraints: {directives['constraints']}, preferences: {directives['preferences']}")
            return directives

        except requests.exceptions.HTTPError as e:
            self.get_logger().error(f"Ollama HTTP failure: {e.response.text}")
            return dict(empty_directives)
        except Exception as e:
            self.get_logger().error(f"General LLM error: {e}")
            return dict(empty_directives)

    def _extract_directive_list(self, parsed_json, key_hints):
        if not isinstance(parsed_json, dict):
            return []
        for key, value in parsed_json.items():
            key_lower = key.lower()
            if any(hint in key_lower for hint in key_hints):
                if isinstance(value, list):
                    return value
                if isinstance(value, str) and value:
                    return [value]
        return []

    def wants_to_remove_constraints(self, user_text):
        text_lower = user_text.lower()
        for keyword in self.removal_keywords:
            if keyword in text_lower:
                return True
        return False

    def extract_removal_targets(self, user_text):
        text_lower = user_text.lower()
        matches = [room for room in self.room_data if room in text_lower or any(alias in text_lower for alias, target in self.room_aliases.items() if target == room)]

        return [room for room in matches if not any(room != other and room in other for other in matches)]

    def _find_mentioned_rooms(self, user_text):

        text_lower = user_text.lower()
        matches = [room for room in self.room_data if room in text_lower or any(alias in text_lower for alias, target in self.room_aliases.items() if target == room)]

        return [room for room in matches if not any(room != other and room in other for other in matches)]

    def command_callback(self, msg):
        user_text = msg.data.strip()

        if not user_text:
            self.get_logger().warn("Empty command received. Ignoring.")
            return

        self.get_logger().info(f"Command received from the user: '{user_text}'")
        self._execute_semantic_command_with_logging(user_text)

    def wants_to_discard(self, user_text):
        text_lower = user_text.lower()
        for keyword in self.discard_keywords:
            if keyword in text_lower:
                return True
        return False

    def execute_semantic_command(self, user_text):

        directives = self.extract_llm_directives(user_text)

        plan, unknown_names = ground(directives, self.room_data)
        for category, names in unknown_names.items():
            for name in names:
                self.get_logger().warn(f"The LLM suggested an unknown room ({category}): {name}")

        removal_mode = self.wants_to_remove_constraints(user_text)
        constraints_changed = removal_mode or bool(plan.constraints or plan.preferences)

        if removal_mode:
            removal_targets = self.extract_removal_targets(user_text)
            self._remove_constraints_and_preferences(removal_targets)
            self.get_logger().info(f"Constraints/preferences removed -> {removal_targets}")
            self.interaction_history.append(f"remove constraint/preference -> {removal_targets}")
        elif plan.constraints or plan.preferences:
            self._merge_constraints_and_preferences(plan)
            self.get_logger().info(
                f"Active constraints: {[c.target for c in self.active_constraints]}. "
                f"Active preferences: {[p.target for p in self.active_preferences]}."
            )
            self.interaction_history.append(
                f"constraint/preference -> {[c.target for c in plan.constraints]} / {[p.target for p in plan.preferences]}"
            )

        if constraints_changed:
            self.publish_active_constraints()

        mentioned_rooms = self._find_mentioned_rooms(user_text)
        if not mentioned_rooms and plan.actions:
            hallucinated_targets = [action.target for action in plan.actions]
            self.get_logger().warn(
                f"The LLM proposed destinations not mentioned by the user (possible hallucination): {hallucinated_targets}. Discarding them."
            )
            plan.actions = []

        if not plan.actions:

            ambiguous = (
                not mentioned_rooms
                and not unknown_names["destinations"]
                and not plan.constraints
                and not plan.preferences
            )

            if ambiguous:
                self.get_logger().warn("Ambiguous command: no destination identified. Requesting clarification.")
                self.interaction_history.append("clarification requested -> ambiguous command")
                self.publish_clarification_request(user_text)
            else:
                self.get_logger().warn("No valid rooms found in the command.")

            return

        destination_names = [action.target for action in plan.actions]

        discard = self.wants_to_discard(user_text)
        if discard:
            self.get_logger().warn("Discard command detected: clearing the queue without resuming previous actions.")
            self.interaction_history.append(f"discard -> {destination_names}")
        else:
            self.get_logger().info("Accumulate command: execute the new destination first and resume previous actions later.")
            self.interaction_history.append(f"accumulate -> {destination_names}")

        if constraints_changed:
            self.get_logger().info(
                f"Waiting {self.costmap_sync_delay_seconds}s for Nav2 to process the updated cost map..."
            )

            def send_after_costmap_sync():
                self._pending_command_timer.cancel()
                self._pending_command_timer = None
                self.sap_executor.enqueue(plan.actions, discard)
                pending_names = [action.target for action in self.sap_executor.pending_actions]
                self.get_logger().info(f"Pending action queue (Pk): {pending_names}.")

            self._pending_command_timer = self.create_timer(self.costmap_sync_delay_seconds, send_after_costmap_sync)
            return

        self.sap_executor.enqueue(plan.actions, discard)

        pending_names = [action.target for action in self.sap_executor.pending_actions]
        self.get_logger().info(f"Pending action queue (Pk): {pending_names}.")

    def _merge_constraints_and_preferences(self, plan):
        for constraint in plan.constraints:
            self.active_constraints = [
                c for c in self.active_constraints
                if not (c.constraint_type == constraint.constraint_type and c.target == constraint.target)
            ]
            self.active_constraints.append(constraint)
        for preference in plan.preferences:
            self.active_preferences = [
                p for p in self.active_preferences
                if not (p.preference_type == preference.preference_type and p.target == preference.target)
            ]
            self.active_preferences.append(preference)

    def _remove_constraints_and_preferences(self, targets):
        self.active_constraints = [c for c in self.active_constraints if c.target not in targets]
        self.active_preferences = [p for p in self.active_preferences if p.target not in targets]

    def publish_state(self):
        self.publish_cognitive_state()
        self.publish_semantic_action_plan()

    def publish_cognitive_state(self):
        current_action = self.sap_executor.current_action
        summary = {
            "active_goal_Gk": current_action.target if current_action is not None else None,
            "pending_actions_Pk": [action.target for action in self.sap_executor.pending_actions],
            "history_Hk": self.interaction_history[-10:],
        }
        msg = String()
        msg.data = json.dumps(summary, ensure_ascii=False, indent=2)
        self.cognitive_state_publisher.publish(msg)

    def publish_active_constraints(self):
        summary = {
            "constraints": [c.to_dict() for c in self.active_constraints],
            "preferences": [p.to_dict() for p in self.active_preferences],
        }
        msg = String()
        msg.data = json.dumps(summary, ensure_ascii=False, indent=2)
        self.constraints_publisher.publish(msg)

    def publish_semantic_action_plan(self):
        plan = [action.to_dict() for action in self.sap_executor.full_plan]
        msg = String()
        msg.data = json.dumps(plan, ensure_ascii=False, indent=2)
        self.sap_publisher.publish(msg)

    def publish_replanning_event(self, event):
        msg = String()
        msg.data = json.dumps(event, ensure_ascii=False, indent=2)
        self.replanning_events_publisher.publish(msg)

    def publish_clarification_request(self, user_text):
        summary = {
            "user_command": user_text,
            "reason": "ambiguous command: no destination identified",
        }
        msg = String()
        msg.data = json.dumps(summary, ensure_ascii=False, indent=2)
        self.clarification_publisher.publish(msg)

    def _timed_extract_llm_directives(self, user_text):
        start_time = time.time()
        directives = self._original_extract_llm_directives(user_text)
        self._last_llm_latency_seconds = time.time() - start_time
        self._last_llm_directives = directives
        return directives

    def _snapshot_cognitive_state(self):
        current_action = self.sap_executor.current_action
        return {
            "active_goal_Gk": current_action.target if current_action is not None else None,
            "pending_actions_Pk": [action.target for action in self.sap_executor.pending_actions],
            "history_Hk": self.interaction_history[-10:],
        }

    def _snapshot_sap(self):
        return [action.to_dict() for action in self.sap_executor.full_plan]

    def _execute_semantic_command_with_logging(self, user_text):
        self._interaction_counter += 1
        interaction_id = self._interaction_counter

        discard_mode = self.wants_to_discard(user_text)
        removal_mode = self.wants_to_remove_constraints(user_text)

        cognitive_state_before = self._snapshot_cognitive_state()
        sap_before = self._snapshot_sap()

        self.execute_semantic_command(user_text)

        cognitive_state_after = self._snapshot_cognitive_state()
        sap_after = self._snapshot_sap()

        self.publish_planning_event({
            "interaction_id": interaction_id,
            "user_command": user_text,
            "discard_mode": discard_mode,
            "removal_mode": removal_mode,
            "llm_directives": self._last_llm_directives,
            "planning_latency_seconds": self._last_llm_latency_seconds,
            "cognitive_state_before": cognitive_state_before,
            "cognitive_state_after": cognitive_state_after,
            "sap_before": sap_before,
            "sap_after": sap_after,
        })

    def publish_planning_event(self, event):
        msg = String()
        msg.data = json.dumps(event, ensure_ascii=False, indent=2)
        self.planning_events_publisher.publish(msg)

def main(args=None):
    rclpy.init(args=args)
    node = SemanticNavigator()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down the Semantic Navigator...")
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
