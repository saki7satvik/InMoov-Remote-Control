import json
import time

# Try importing hardware libraries
try:
    from adafruit_servokit import ServoKit
    import busio
    from board import SCL, SDA
    _HAS_HARDWARE = True
except ImportError:
    _HAS_HARDWARE = False

class HAL:
    def __init__(self, config_file="servo_map.json"):
        self.config_file = config_file
        self.simulation_mode = not _HAS_HARDWARE
        self.controllers = {} # Stores ServoKit objects
        self.servos = {}      # Stores servo definitions by ID ('a', 'b', etc.)
        self.current_state = {} # Stores current angle of each servo {'a': 90, 'b': 120}
        
        # 1. Load Configuration
        self._load_config()
        
        # 2. Initialize Hardware (if available)
        self._init_hardware()

        # 3. Set Default Angles & Initialize State
        print("[HAL] Setting default pose...")
        defaults = {s_id: cfg['default'] for s_id, cfg in self.servos.items()}
        
        # We use our own function to set defaults, which also populates current_state
        self.apply_values_to_hardware(defaults)

    def _load_config(self):
        """Loads the JSON map into memory."""
        try:
            with open(self.config_file, 'r') as f:
                data = json.load(f)
                
            self.controller_map = data.get("controllers", {})
            
            # Create a quick lookup dictionary: self.servos['a'] = {config...}
            for s in data.get("servos", []):
                self.servos[s["id"]] = s
                
            print(f"[HAL] Loaded {len(self.servos)} servo definitions.")
            
        except FileNotFoundError:
            print(f"[HAL] Error: Config file '{self.config_file}' not found.")
            self.servos = {}

    def _init_hardware(self):
        """Creates the ServoKit objects for each board."""
        if self.simulation_mode:
            print("[HAL] Hardware libraries missing. Running in SIMULATION mode.")
            return

        try:
            # Initialize I2C Bus once
            i2c = busio.I2C(SCL, SDA)
            
            # Initialize each board defined in JSON
            for name, info in self.controller_map.items():
                address = int(info['address'], 16)
                print(f"[HAL] Initializing {name} at {info['address']}...")
                kit = ServoKit(channels=16, i2c=i2c, address=address)
                self.controllers[name] = kit
                
        except Exception as e:
            print(f"[HAL] Hardware Initialization Failed: {e}")
            print("[HAL] Fallback to SIMULATION mode.")
            self.simulation_mode = True

    def apply_values_to_hardware(self, values_dict):
        """
        Main entry point to move servos.
        values_dict: {'a': 90, 'b': 120, ...}
        """
        for servo_id, raw_angle in values_dict.items():
            # 1. Validate ID
            if servo_id not in self.servos:
                continue

            config = self.servos[servo_id]
            
            # 2. Clamp Angle (Min/Max logic)
            try:
                angle = float(raw_angle)
            except ValueError:
                continue

            angle = max(config['min'], min(config['max'], angle))

            # 3. Update Internal State (Source of Truth)
            self.current_state[servo_id] = angle

            # 4. Apply to Hardware or Simulate
            if self.simulation_mode:
                # Just print it for debugging if needed
                # print(f"[SIM] {config['label']} ({servo_id}) -> {angle}")
                pass 
            else:
                controller_name = config['controller']
                channel = config['channel']
                
                kit = self.controllers.get(controller_name)
                if kit:
                    try:
                        kit.servo[channel].angle = angle
                    except Exception as e:
                        print(f"[HAL] Error writing to {servo_id}: {e}")

    def get_current_state(self):
        """
        Returns the dictionary of current servo angles.
        Useful for the web UI to know where the sliders should be.
        """
        return self.current_state.copy()

    def get_servo_config(self):
        """Returns the loaded servo configuration (useful for UI generation)."""
        return self.servos

# Quick test if running this file directly
if __name__ == "__main__":
    robot = HAL()
    print("State before move:", robot.get_current_state().get('d'))
    
    print("Moving Mouth (d) to 80...")
    robot.apply_values_to_hardware({'d': 80})
    
    print("State after move:", robot.get_current_state().get('d'))