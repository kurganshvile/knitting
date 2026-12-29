from flask import Flask, jsonify, request, send_file
import json
import os

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
TASKS_FILE = 'task.json'        # только задачи
CATS_FILE = 'categories.json'   # категории отдельно

def read_json(path, default):
    try:
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
    except (json.JSONDecodeError, OSError):
        pass
    return default

def write_json(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

@app.after_request
def no_cache(resp):
    resp.headers['Cache-Control'] = 'no-store'
    return resp

@app.route('/')
def index():
    return send_file('index.html')

@app.route('/api/tasks', methods=['GET'])
def get_tasks():
    return jsonify(read_json(TASKS_FILE, []))

@app.route('/api/tasks', methods=['POST'])
def set_tasks():
    data = request.get_json(silent=True)
    if not isinstance(data, list):
        return jsonify({"error": "expected list"}), 400
    write_json(TASKS_FILE, data)
    return jsonify({"status": "ok"})

@app.route('/api/categories', methods=['GET'])
def get_categories():
    return jsonify(read_json(CATS_FILE, []))

@app.route('/api/categories', methods=['POST'])
def set_categories():
    data = request.get_json(silent=True)
    if not isinstance(data, list):
        return jsonify({"error": "expected list"}), 400
    write_json(CATS_FILE, data)
    return jsonify({"status": "ok"})

if __name__ == '__main__':
    if not os.path.exists(TASKS_FILE):
        write_json(TASKS_FILE, [])
    if not os.path.exists(CATS_FILE):
        write_json(CATS_FILE, [])
    print("Сервер запущен: http://localhost:5000")
    print("Задачи -> task.json | Категории -> categories.json")
    app.run(port=5000, debug=True)