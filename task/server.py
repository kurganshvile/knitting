from flask import Flask, jsonify, request, send_file
import json
import os

app = Flask(__name__, static_folder='.', static_url_path='')
TASK_FILE = 'task.json'

def load_tasks():
    if os.path.exists(TASK_FILE):
        with open(TASK_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

def save_tasks(tasks):
    with open(TASK_FILE, 'w', encoding='utf-8') as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)

@app.route('/')
def index():
    return send_file('index.html')

@app.route('/api/tasks', methods=['GET'])
def get_tasks():
    return jsonify(load_tasks())

@app.route('/api/tasks', methods=['POST'])
def update_tasks():
    tasks = request.json
    save_tasks(tasks)
    return jsonify({"status": "success"})

if __name__ == '__main__':
    if not os.path.exists(TASK_FILE):
        save_tasks([])
    print("✅ Сервер запущен! Откройте в браузере: http://localhost:5000")
    print("💡 Данные теперь сохраняются в файл task.json")
    app.run(port=5000, debug=True)