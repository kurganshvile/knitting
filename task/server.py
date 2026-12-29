from flask import Flask, jsonify, request, send_file
import json
import os

app = Flask(__name__)
TASKS_FILE = 'task.json'          # только задачи — как вы и просили
CATS_FILE = 'categories.json'     # список категорий отдельно

def read_json(path, default):
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return default

def write_json(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

@app.route('/')
def index():
    return send_file('index.html')

@app.route('/api/tasks', methods=['GET'])
def get_tasks():
    return jsonify(read_json(TASKS_FILE, []))

@app.route('/api/tasks', methods=['POST'])
def set_tasks():
    write_json(TASKS_FILE, request.json)
    return jsonify({"status": "ok"})

@app.route('/api/categories', methods=['GET'])
def get_categories():
    return jsonify(read_json(CATS_FILE, []))

@app.route('/api/categories', methods=['POST'])
def set_categories():
    write_json(CATS_FILE, request.json)
    return jsonify({"status": "ok"})

if __name__ == '__main__':
    if not os.path.exists(TASKS_FILE):
        write_json(TASKS_FILE, [])
    if not os.path.exists(CATS_FILE):
        write_json(CATS_FILE, [])
    print("Сервер запущен: http://localhost:5000")
    print("Задачи -> task.json, категории -> categories.json")
    app.run(port=5000, debug=True)