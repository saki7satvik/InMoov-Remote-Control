import json
import time
import os

DATA_FILE = "motion_library.json"

class MotionEngine:
    def __init__(self, hal):
        self.hal = hal
        self.data = {
            "poses": {},
            "sequences": {}
        }
        self._load_data()

    def _load_data(self):
        """Loads poses and sequences from disk."""
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, 'r') as f:
                    self.data = json.load(f)
                print(f"[MotionEngine] Loaded {len(self.data['poses'])} poses and {len(self.data['sequences'])} sequences.")
            except Exception as e:
                print(f"[MotionEngine] Error loading data: {e}")

    def _save_data(self):
        """Writes current memory to disk."""
        try:
            with open(DATA_FILE, 'w') as f:
                json.dump(self.data, f, indent=2)
        except Exception as e:
            print(f"[MotionEngine] Error saving data: {e}")

    # --- POSE MANAGEMENT ---

    def record_single_pose(self, name, description=""):
        """
        Captures the current state of the robot from HAL 
        and saves it as a named pose.
        """
        current_angles = self.hal.get_current_state()
        
        self.data["poses"][name] = {
            "description": description,
            "angles": current_angles
        }
        self._save_data()
        print(f"[MotionEngine] Pose '{name}' saved.")
        return True

    def delete_pose(self, name):
        if name in self.data["poses"]:
            del self.data["poses"][name]
            self._save_data()
            return True
        return False

    def load_pose(self, name):
        """Immediate execution of a single pose."""
        if name in self.data["poses"]:
            target_angles = self.data["poses"][name]["angles"]
            self.hal.apply_values_to_hardware(target_angles)
            return True
        return False

    # --- SEQUENCE MANAGEMENT ---

    def record_sequence(self, name, steps):
        """
        Saves a list of steps. 
        steps = [{'pose': 'pose_name', 'duration': 1.0}, ...]
        """
        self.data["sequences"][name] = steps
        self._save_data()
        print(f"[MotionEngine] Sequence '{name}' saved with {len(steps)} steps.")

    def delete_sequence(self, name):
        if name in self.data["sequences"]:
            del self.data["sequences"][name]
            self._save_data()
            return True
        return False

    def run_sequence(self, name):
        """
        Executes a sequence step-by-step.
        Blocking function (should be run in a thread).
        """
        if name not in self.data["sequences"]:
            print(f"[MotionEngine] Sequence '{name}' not found.")
            return False

        steps = self.data["sequences"][name]
        print(f"[MotionEngine] Starting Sequence: {name}")

        for step in steps:
            pose_name = step.get('pose')
            duration = step.get('duration', 1.0) # Default 1 second wait

            # 1. Load the pose
            if pose_name in self.data["poses"]:
                target = self.data["poses"][pose_name]["angles"]
                self.hal.apply_values_to_hardware(target)
            else:
                print(f"[MotionEngine] Warning: Pose '{pose_name}' inside sequence not found.")

            # 2. Wait for the duration
            time.sleep(duration)
        
        print(f"[MotionEngine] Sequence '{name}' complete.")
        return True

    def get_library(self):
        """Returns the full list of poses and sequences for the UI."""
        return self.data