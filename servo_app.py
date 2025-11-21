from flask import Flask, render_template, request, jsonify
import threading
from hal import HAL
from motion_engine import MotionEngine

app = Flask(__name__)

# 1. Init Hardware
robot = HAL()

# 2. Init Motion Engine (Passes HAL to it)
engine = MotionEngine(robot)

@app.route('/')
def index():
    return render_template('index.html')

# --- HAL ROUTES ---

@app.route('/api/config')
def get_config():
    return jsonify(robot.get_servo_config())

@app.route('/api/status')
def get_status():
    return jsonify(robot.get_current_state())

@app.route('/api/set', methods=['POST'])
def set_servo():
    data = request.get_json()
    thread = threading.Thread(target=robot.apply_values_to_hardware, args=(data,))
    thread.start()
    return jsonify({"status": "ok"})

@app.route('/api/reset', methods=['POST'])
def reset_robot():
    config = robot.get_servo_config()
    defaults = {s_id: cfg['default'] for s_id, cfg in config.items()}
    thread = threading.Thread(target=robot.apply_values_to_hardware, args=(defaults,))
    thread.start()
    return jsonify({"status": "reset", "values": defaults})

# --- MOTION ENGINE ROUTES ---

@app.route('/api/library')
def get_library():
    """Get all saved poses and sequences."""
    return jsonify(engine.get_library())

@app.route('/api/pose/save', methods=['POST'])
def save_pose():
    data = request.get_json()
    name = data.get('name')
    desc = data.get('description', '')
    
    if not name: 
        return jsonify({"error": "Name required"}), 400
        
    engine.record_single_pose(name, desc)
    return jsonify({"status": "saved", "library": engine.get_library()})

@app.route('/api/pose/load', methods=['POST'])
def load_pose():
    data = request.get_json()
    name = data.get('name')
    # Run in thread to allow instant UI response
    threading.Thread(target=engine.load_pose, args=(name,)).start()
    return jsonify({"status": "loading"})

@app.route('/api/pose/delete', methods=['POST'])
def delete_pose():
    data = request.get_json()
    engine.delete_pose(data.get('name'))
    return jsonify({"status": "deleted", "library": engine.get_library()})

@app.route('/api/sequence/save', methods=['POST'])
def save_sequence():
    data = request.get_json()
    name = data.get('name')
    steps = data.get('steps') # List of {pose: name, duration: x}
    
    if not name or not steps:
        return jsonify({"error": "Invalid data"}), 400
        
    engine.record_sequence(name, steps)
    return jsonify({"status": "saved", "library": engine.get_library()})

@app.route('/api/sequence/run', methods=['POST'])
def run_sequence():
    data = request.get_json()
    name = data.get('name')
    # IMPORTANT: Run sequences in a thread or the server will freeze!
    threading.Thread(target=engine.run_sequence, args=(name,)).start()
    return jsonify({"status": "running"})

@app.route('/api/sequence/delete', methods=['POST'])
def delete_sequence():
    data = request.get_json()
    engine.delete_sequence(data.get('name'))
    return jsonify({"status": "deleted", "library": engine.get_library()})

if __name__ == '__main__':
    print("--- Starting InMoov Motion Server ---")
    app.run(host='0.0.0.0', port=5000, debug=True)