import json
import os
from flask import Flask, jsonify, request, send_from_directory

BASE = os.path.dirname(os.path.abspath(__file__))
TASKS_FILE = os.path.join(BASE, 'task.json')        # только задачи
CATS_FILE = os.path.join(BASE, 'categories.json')   # только категории

SEED_CATS = ['Уборка и расчистка', 'Обогрев и коммуникации', 'Транспорт и техника', 'Склад и запасы']
SEED_TASKS = [
    {"id": 1, "category": "Уборка и расчистка", "title": "Очистка кровли от снега и наледи", "progress": 80, "dueDate": "2027-01-15"},
    {"id": 2, "category": "Уборка и расчистка", "title": "Обработка дорожек противогололёдными материалами", "progress": 100, "dueDate": "2026-12-20"},
    {"id": 3, "category": "Обогрев и коммуникации", "title": "Утепление наружных трубопроводов", "progress": 45, "dueDate": "2027-02-01"},
    {"id": 4, "category": "Транспорт и техника", "title": "Замена шин и проверка АКБ", "progress": 100, "dueDate": "2026-11-30"},
    {"id": 5, "category": "Склад и запасы", "title": "Закупка реагентов на сезон", "progress": 60, "dueDate": "2026-12-10"},
]

app = Flask(__name__, static_folder=BASE, static_url_path='')


def write(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def read(path, default):
    if not os.path.exists(path):
        write(path, default)
        return default
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, list) else default
    except (ValueError, OSError):
        return default


@app.get('/')
def index():
    return send_from_directory(BASE, 'index.html')


@app.get('/api/tasks')
def get_tasks():
    return jsonify(read(TASKS_FILE, SEED_TASKS))


@app.post('/api/tasks')
def set_tasks():
    data = request.get_json(silent=True)
    if not isinstance(data, list):
        return jsonify(error='Ожидается массив задач'), 400
    write(TASKS_FILE, data)
    return jsonify(ok=True, count=len(data))


@app.get('/api/categories')
def get_cats():
    return jsonify(read(CATS_FILE, SEED_CATS))


@app.post('/api/categories')
def set_cats():
    data = request.get_json(silent=True)
    if not isinstance(data, list):
        return jsonify(error='Ожидается массив названий'), 400
    write(CATS_FILE, [str(c) for c in data])
    return jsonify(ok=True, count=len(data))


if __name__ == '__main__':
    read(TASKS_FILE, SEED_TASKS)
    read(CATS_FILE, SEED_CATS)
    print('Откройте в браузере: http://localhost:5000')
    app.run(port=5000, debug=True)