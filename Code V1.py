# servo_server.py
from flask import Flask, request, jsonify, render_template_string
from flask_cors import CORS
import json
import threading
import os

# Try to import hardware libraries; fallback to stub behavior if unavailable
HAVE_HARDWARE = False
try:
    from adafruit_servokit import ServoKit
    import busio
    from board import SCL, SDA
    i2c = busio.I2C(SCL, SDA)
    HEAD = ServoKit(channels=16, i2c=i2c, address=0x40)
    RH   = ServoKit(channels=16, i2c=i2c, address=0x41)
    RS   = ServoKit(channels=16, i2c=i2c, address=0x42)
    LH   = ServoKit(channels=16, i2c=i2c, address=0x43)
    LS   = ServoKit(channels=16, i2c=i2c, address=0x44)
    HAVE_HARDWARE = True
except Exception:
    HAVE_HARDWARE = False
    HEAD = RH = RS = LH = LS = None
    print("Hardware libraries not found — running in stub mode (will print updates).")

POSES_FILE = "poses.json"

# Mapping letter -> (device name used in code, servo index)
LETTER_MAP = {
    "a": ("HEAD", 0),
    "b": ("HEAD", 1),
    "c": ("HEAD", 2),
    "d": ("HEAD", 3),  # mouth limited 40-90
    "e": ("HEAD", 4),
    "f": ("RH", 0),
    "g": ("RH", 1),
    "h": ("RH", 2),
    "i": ("RH", 3),
    "j": ("RH", 4),
    "k": ("RH", 5),
    "l": ("LH", 0),
    "m": ("LH", 1),
    "n": ("LH", 2),
    "o": ("LH", 3),
    "p": ("LH", 4),
    "q": ("LH", 5),
    "r": ("RS", 0),
    "s": ("RS", 1),
    "t": ("RS", 2),
    "u": ("RS", 3),
    "v": ("LS", 0),
    "w": ("LS", 1),
    "x": ("LS", 2),
    "y": ("LS", 3),
}

# Human-friendly labels (Option B: "Name (letter)")
LABELS = {
    "a": "Eye Up/Down",
    "b": "Eye Left/Right",
    "c": "Neck Left/Right",
    "d": "Mouth",
    "e": "Neck Up/Down",
    "f": "Right Thumb",
    "g": "Right Index",
    "h": "Right Middle",
    "i": "Right Ring",
    "j": "Right Pinky",
    "k": "Right Wrist",
    "l": "Left Thumb",
    "m": "Left Index",
    "n": "Left Middle",
    "o": "Left Ring",
    "p": "Left Pinky",
    "q": "Left Wrist",
    "r": "Right Shoulder inside chest",
    "s": "Right Shoulder forward/back",
    "t": "Right shoulder up/down",
    "u": "Right Elbow",
    "v": "Left Shoulder inside chest",
    "w": "Left Shoulder forward/back",
    "x": "Left shoulder up/down",
    "y": "Left Elbow",
}

# Default / initial pose (same as your defaults)
def default_pose():
    p = {
        "a": 90, "b": 90, "c": 80, "d": 40, "e": 90,
        "f": 180, "g": 0, "h": 0, "i": 0, "j": 0, "k": 0,
        "l": 180, "m": 180, "n": 180, "o": 180, "p": 180, "q": 180,
        "r": 90, "s": 90, "t": 90, "u": 180,
        "v": 90, "w": 90, "x": 90, "y": 180
    }
    return p

MOUTH_MIN = 40
MOUTH_MAX = 90

def apply_values_to_hardware(values: dict):
    """
    values: dict mapping letter -> int angle
    Runs in a separate thread to avoid blocking Flask request.
    """
    if not HAVE_HARDWARE:
        print("[STUB] Applying values:", values)
        return
    kits = {"HEAD": HEAD, "RH": RH, "RS": RS, "LH": LH, "LS": LS}
    for letter, val in values.items():
        if letter not in LETTER_MAP:
            continue
        devname, idx = LETTER_MAP[letter]
        kit = kits.get(devname)
        if not kit:
            continue
        try:
            kit.servo[idx].angle = int(val)
        except Exception as e:
            print(f"Error setting {letter} ({devname}.{idx}) to {val}: {e}")

# Poses file utilities
def ensure_poses_file():
    if not os.path.exists(POSES_FILE):
        with open(POSES_FILE, "w") as f:
            json.dump({"poses": []}, f, indent=2)

def load_poses():
    ensure_poses_file()
    with open(POSES_FILE, "r") as f:
        try:
            data = json.load(f)
            return data.get("poses", [])
        except Exception:
            return []

def save_pose_obj(pose_obj):
    poses = load_poses()
    poses.append(pose_obj)
    with open(POSES_FILE, "w") as f:
        json.dump({"poses": poses}, f, indent=2)

def delete_pose_at(index):
    poses = load_poses()
    try:
        poses.pop(index)
    except Exception:
        return False
    with open(POSES_FILE, "w") as f:
        json.dump({"poses": poses}, f, indent=2)
    return True

# Flask app and routes
app = Flask(__name__)
CORS(app)

HTML = """<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Servo Control — Friendly Labels (Option B)</title>
  <style>
    body { 
        font-family: system-ui, Arial; 
        padding: 18px; 
        background:#f7f7fb; 
        color:#111; 
        margin:0;
    }

    h1 { margin: 0 0 10px 0 }

    /* Main grid responsive */
    .container {
        display: grid;
        gap: 12px;
        grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
    }

    /* Ensures phones stack one per row */
    @media (max-width: 700px) {
        .container {
            grid-template-columns: 1fr;
        }
    }

    /* Tablet mode → 2 columns */
    @media (min-width: 701px) and (max-width: 1100px) {
        .container {
            grid-template-columns: repeat(2, 1fr);
        }
    }

    .card { 
        background:white; 
        padding:14px; 
        border-radius:12px; 
        box-shadow:0 8px 20px rgba(0,0,0,0.06);
    }

    .row { 
        display:flex; 
        align-items:center; 
        gap:10px; 
        margin:12px 0;
        flex-wrap: wrap;
    }

    label { 
        width: 220px; 
        font-size: 14px;
    }

    input[type=range] { 
        flex: 1; 
        min-width: 140px;
    }

    input[type=number] { 
        width: 70px; 
        padding: 6px; 
        border-radius: 6px; 
        border: 1px solid #ddd;
    }

    /* On very small phones, make rows vertical */
    @media (max-width: 450px) {
        .row {
            flex-direction: column;
            align-items: flex-start;
        }
        label {
            width: 100%;
        }
        input[type=number] {
            width: 100%;
        }
        input[type=range] {
            width: 100%;
        }
    }

    /* Save + Reset layout */
    .controls-wrapper {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 15px;
    }

    @media (max-width: 600px) {
        .controls-wrapper {
            flex-direction: column;
        }
    }

    button { 
        padding: 10px 14px; 
        border-radius: 8px; 
        border: none; 
        cursor: pointer; 
        background:#0b5cff; 
        color:white;
        font-size: 14px;
    }

    button.secondary { 
        background:#eee; 
        color:#111;
    }

    .pose-list { 
        margin-top:10px; 
        display:flex; 
        flex-direction:column; 
        gap:6px; 
        max-height:200px; 
        overflow:auto;
    }

    .pose-item { 
        display:flex; 
        gap:8px; 
        align-items:center; 
        justify-content:space-between; 
        padding:10px; 
        border-radius:8px; 
        background:#fafafa; 
        border:1px solid #eee;
        flex-wrap: wrap;
    }

    /* Buttons inside saved pose card */
    .pose-item button {
        padding: 6px 10px;
        font-size: 13px;
    }

    .small { font-size:13px; color:#555 }
</style>

</head>
<body>
  <h1>Servo Pockets & Poses — Friendly Names</h1>
  <p class="small">Mouth slider (Mouth) limited to 40–90. Drag to update in real time. Number boxes accept direct input.</p>

  <div class="container">
    <div class="card" id="head-card"><strong>Head (a–e)</strong>
      <div id="head-sliders"></div>
    </div>

    <div class="card" id="rhand-card"><strong>Right Hand (f–k)</strong>
      <div id="rhand-sliders"></div>
    </div>

    <div class="card" id="lhand-card"><strong>Left Hand (l–q)</strong>
      <div id="lhand-sliders"></div>
    </div>

    <div class="card" id="rsh-card"><strong>Right Shoulder (r–u)</strong>
      <div id="rsh-sliders"></div>
    </div>

    <div class="card" id="lsh-card"><strong>Left Shoulder (v–y)</strong>
      <div id="lsh-sliders"></div>
    </div>
  </div>

  <div style="margin-top:14px; display:flex; gap:8px; align-items:center;">
    <button id="reset">Reset (default)</button>
    <button id="save">Save Pose</button>

    <div style="margin-left:12px;">
      <input id="poseName" placeholder="Pose name" style="padding:6px; border-radius:6px; border:1px solid #ddd" />
      <input id="poseDesc" placeholder="Description" style="padding:6px; border-radius:6px; border:1px solid #ddd; margin-left:6px" />
    </div>
  </div>

  <div style="margin-top:12px" class="card">
    <strong>Saved Poses</strong>
    <div id="poses" class="pose-list"></div>
  </div>

<script>
const labelMap = JSON.parse(`""" + json.dumps(LABELS) + """`);
const letterOrder = Object.keys(labelMap);
const pockets = {
  "head": ['a','b','c','d','e'],
  "rhand": ['f','g','h','i','j','k'],
  "lhand": ['l','m','n','o','p','q'],
  "rsh": ['r','s','t','u'],
  "lsh": ['v','w','x','y']
};
const mouthLetter = 'd';
const mouthMin = 40, mouthMax = 90;

function createSlider(letter, container) {
  const wrapper = document.createElement('div');
  wrapper.className = 'row';
  const label = document.createElement('label');
  const friendly = labelMap[letter] || letter;
  label.textContent = `${friendly} (${letter})`;
  const slider = document.createElement('input');
  slider.type = 'range';
  slider.min = (letter === mouthLetter ? mouthMin : 0);
  slider.max = (letter === mouthLetter ? mouthMax : 180);
  slider.value = 90;
  slider.id = 's_'+letter;
  const num = document.createElement('input');
  num.type = 'number';
  num.min = slider.min;
  num.max = slider.max;
  num.value = slider.value;
  num.id = 'n_'+letter;

  wrapper.appendChild(label);
  wrapper.appendChild(slider);
  wrapper.appendChild(num);
  container.appendChild(wrapper);

  let sendTimer = null;
  const sendValue = () => {
    const v = parseInt(slider.value);
    num.value = v;
    sendSingle(letter, v);
  };

  slider.addEventListener('input', () => {
    num.value = slider.value;
    if (sendTimer) clearTimeout(sendTimer);
    sendTimer = setTimeout(sendValue, 60);
  });

  slider.addEventListener('change', () => {
    sendValue();
  });

  num.addEventListener('change', () => {
    let v = parseInt(num.value);
    if (isNaN(v)) v = slider.min;
    if (v < slider.min) v = slider.min;
    if (v > slider.max) v = slider.max;
    slider.value = v;
    num.value = v;
    sendSingle(letter, v);
  });

  num.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { num.dispatchEvent(new Event('change')); }
  });

  return {slider, num};
}

function buildUI(){
  for (const pocketName in pockets){
    const container = document.getElementById(pocketName+'-sliders');
    pockets[pocketName].forEach(letter => {
      createSlider(letter, container);
    });
  }
}

function collectAllValues(){
  const out = {};
  letterOrder.forEach(l => {
    const n = document.getElementById('n_'+l);
    out[l] = parseInt(n.value) || 0;
  });
  return out;
}

let lastSend = 0;
function sendSingle(letter, value){
  const payload = {};
  payload[letter] = value;
  const now = Date.now();
  if (now - lastSend < 20) {
    setTimeout(()=> sendSingle(letter, value), 30);
    return;
  }
  lastSend = now;
  fetch('/set', {
    method:'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify(payload)
  }).catch(()=>{});
}

function sendAll(values){
  fetch('/set_all', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify(values)
  }).catch(()=>{});
}

document.addEventListener('DOMContentLoaded', () => {
  buildUI();
  loadPoses();

  // initialize UI with defaults from server
  fetch('/default_values').then(r=>r.json()).then(data=>{
    Object.keys(data).forEach(k=>{
      const s = document.getElementById('s_'+k);
      const n = document.getElementById('n_'+k);
      if (s) s.value = data[k];
      if (n) n.value = data[k];
    });
  });

  document.getElementById('reset').addEventListener('click', () => {
    fetch('/reset', {method:'POST'}).then(()=> {
      fetch('/default_values').then(r=>r.json()).then(data=>{
        Object.keys(data).forEach(k=>{
          const s = document.getElementById('s_'+k);
          const n = document.getElementById('n_'+k);
          if (s) s.value = data[k];
          if (n) n.value = data[k];
        });
      });
    });
  });

  document.getElementById('save').addEventListener('click', ()=>{
    const name = document.getElementById('poseName').value.trim();
    if(!name){ alert('Please enter a pose name'); return; }
    const desc = document.getElementById('poseDesc').value.trim();
    const vals = collectAllValues();
    fetch('/save', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({name,desc,values:vals})
    }).then(r=>r.json()).then(resp=>{
      if (resp.ok) {
        loadPoses();
        document.getElementById('poseName').value = '';
        document.getElementById('poseDesc').value = '';
      } else {
        alert('Save failed');
      }
    });
  });

});

function loadPoses(){
  fetch('/poses').then(r=>r.json()).then(data=>{
    const container = document.getElementById('poses');
    container.innerHTML = '';
    (data.poses || []).forEach((p, idx)=>{
      const item = document.createElement('div');
      item.className = 'pose-item';
      const left = document.createElement('div');
      left.innerHTML = `<strong>${p.name}</strong><div class="small">${p.desc||''}</div>`;
      const right = document.createElement('div');
      const loadBtn = document.createElement('button');
      loadBtn.textContent = 'Load';
      loadBtn.className = 'secondary';
      loadBtn.style.background='#0b5cff';
      loadBtn.style.color='#fff';
      loadBtn.onclick = ()=>{
        const vals = p.values;
        Object.keys(vals).forEach(k=>{
          const s = document.getElementById('s_'+k);
          const n = document.getElementById('n_'+k);
          if (s) s.value = vals[k];
          if (n) n.value = vals[k];
        });
        sendAll(vals);
      };
      const delBtn = document.createElement('button');
      delBtn.textContent = 'Delete';
      delBtn.className = 'secondary';
      delBtn.onclick = ()=>{
        if (!confirm('Delete pose?')) return;
        fetch('/delete_pose', {
          method:'POST',
          headers:{'Content-Type':'application/json'},
          body: JSON.stringify({index: idx})
        }).then(()=> loadPoses());
      };
      right.appendChild(loadBtn);
      right.appendChild(delBtn);
      item.appendChild(left);
      item.appendChild(right);
      container.appendChild(item);
    });
  });
}
</script>
</body>
</html>
"""

@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/default_values")
def default_values_route():
    return jsonify(default_pose())

@app.route("/set", methods=["POST"])
def set_single():
    payload = request.get_json(force=True)
    # enforce mouth limits and sanitize
    sanitized = {}
    for k, v in payload.items():
        if k not in LETTER_MAP:
            continue
        try:
            iv = int(v)
        except:
            continue
        if k == "d":
            iv = max(MOUTH_MIN, min(MOUTH_MAX, iv))
        else:
            iv = max(0, min(180, iv))
        sanitized[k] = iv
    if sanitized:
        threading.Thread(target=apply_values_to_hardware, args=(sanitized,)).start()
    return jsonify({"ok": True, "applied": sanitized})

@app.route("/set_all", methods=["POST"])
def set_all():
    payload = request.get_json(force=True)
    sanitized = {}
    for k in LETTER_MAP.keys():
        if k in payload:
            try:
                iv = int(payload[k])
            except:
                iv = default_pose().get(k, 0)
            if k == "d":
                iv = max(MOUTH_MIN, min(MOUTH_MAX, iv))
            else:
                iv = max(0, min(180, iv))
            sanitized[k] = iv
    if sanitized:
        threading.Thread(target=apply_values_to_hardware, args=(sanitized,)).start()
    return jsonify({"ok": True, "applied": sanitized})

@app.route("/reset", methods=["POST"])
def reset_route():
    vals = default_pose()
    threading.Thread(target=apply_values_to_hardware, args=(vals,)).start()
    return jsonify({"ok": True})

@app.route("/save", methods=["POST"])
def save_route():
    data = request.get_json(force=True)
    name = data.get("name", "").strip()
    desc = data.get("desc", "").strip()
    values = data.get("values", {})
    if not name:
        return jsonify({"ok": False, "error": "no name"}), 400
    pose_vals = {}
    defaults = default_pose()
    for k in LETTER_MAP.keys():
        try:
            pose_vals[k] = int(values.get(k, defaults[k]))
        except:
            pose_vals[k] = defaults[k]
    save_pose_obj({"name": name, "desc": desc, "values": pose_vals})
    return jsonify({"ok": True})

@app.route("/poses")
def poses_route():
    return jsonify({"poses": load_poses()})

@app.route("/delete_pose", methods=["POST"])
def delete_pose():
    data = request.get_json(force=True)
    idx = data.get("index")
    if idx is None:
        return jsonify({"ok": False}), 400
    ok = delete_pose_at(idx)
    return jsonify({"ok": ok})

if __name__ == "__main__":
    ensure_poses_file()
    print("Starting servo server. Hardware available:", HAVE_HARDWARE)
    app.run(host="0.0.0.0", port=5000, debug=False)
