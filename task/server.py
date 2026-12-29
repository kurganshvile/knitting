from flask import Flask, jsonify, request, send_file, send_from_directory
from werkzeug.utils import secure_filename
from datetime import datetime
import json
import os
import re
import uuid

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
app.config['MAX_CONTENT_LENGTH'] = 128 * 1024 * 1024  # 128 МБ на запрос

BASE = os.path.dirname(os.path.abspath(__file__))
TASKS_FILE = os.path.join(BASE, 'task.json')        # только задачи
CATS_FILE = os.path.join(BASE, 'categories.json')   # категории
JOURNAL_FILE = os.path.join(BASE, 'journal.json')   # записи журнала
PICTURES = os.path.join(BASE, 'pictures')           # фотографии

ALLOWED_EXT = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'}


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


def safe_rel(path):
    """Разрешаем только пути внутри pictures/."""
    if not path:
        return None
    rel = str(path).replace('\\', '/').lstrip('/')
    if rel.startswith('pictures/'):
        rel = rel[len('pictures/'):]
    full = os.path.normpath(os.path.join(PICTURES, rel))
    if not full.startswith(PICTURES + os.sep) and full != PICTURES:
        return None
    return full


@app.after_request
def no_cache(resp):
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@app.route('/')
def index():
    return send_file(os.path.join(BASE, 'index.html'))


@app.route('/pictures/<path:filename>')
def pictures(filename):
    return send_from_directory(PICTURES, filename, conditional=True)


# ---------- данные ----------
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


@app.route('/api/journal', methods=['GET'])
def get_journal():
    return jsonify(read_json(JOURNAL_FILE, []))


@app.route('/api/journal', methods=['POST'])
def set_journal():
    data = request.get_json(silent=True)
    if not isinstance(data, list):
        return jsonify({"error": "expected list"}), 400
    write_json(JOURNAL_FILE, data)
    return jsonify({"status": "ok"})


# ---------- фотографии ----------
@app.route('/api/photos', methods=['POST'])
def upload_photos():
    """pictures/ГГГГ-ММ-ДД/ЧЧ-ММ-СС-ммм__имя.jpg — сортировка по дате и времени добавления."""
    files = request.files.getlist('files')
    if not files:
        return jsonify({"error": "no files"}), 400

    entry = re.sub(r'[^0-9A-Za-z_-]', '', str(request.form.get('entry', '')))[:24]
    os.makedirs(PICTURES, exist_ok=True)
    saved = []

    for f in files:
        original = f.filename or 'photo.jpg'
        ext = os.path.splitext(original)[1].lower()
        if ext not in ALLOWED_EXT:
            ext = '.jpg'
        stem = secure_filename(os.path.splitext(original)[0]) or 'photo'
        stem = stem[:60]

        now = datetime.now()
        day = now.strftime('%Y-%m-%d')
        clock = now.strftime('%H-%M-%S') + '-%03d' % (now.microsecond // 1000)
        folder = os.path.join(PICTURES, day)
        os.makedirs(folder, exist_ok=True)

        prefix = clock + '__' + (('e' + entry + '_') if entry else '')
        name = prefix + stem + ext
        full = os.path.join(folder, name)
        while os.path.exists(full):
            name = prefix + stem + '_' + uuid.uuid4().hex[:4] + ext
            full = os.path.join(folder, name)

        f.save(full)
        rel = day + '/' + name
        saved.append({
            "id": 'p' + uuid.uuid4().hex[:10],
            "name": original,
            "url": '/pictures/' + rel,
            "path": rel,
            "added": int(now.timestamp() * 1000),
            "size": os.path.getsize(full),
            "local": False,
        })

    return jsonify(saved)


@app.route('/api/photos/delete', methods=['POST'])
def delete_photos():
    data = request.get_json(silent=True) or {}
    paths = data.get('paths') or []
    if not isinstance(paths, list):
        return jsonify({"error": "expected list"}), 400

    removed = 0
    for p in paths:
        full = safe_rel(p)
        if full and os.path.isfile(full):
            try:
                os.remove(full)
                removed += 1
                folder = os.path.dirname(full)
                if folder.startswith(PICTURES) and not os.listdir(folder):
                    os.rmdir(folder)
            except OSError:
                pass
    return jsonify({"status": "ok", "removed": removed})


@app.route('/api/photos/index', methods=['GET'])
def photos_index():
    """Дерево папки pictures: дата -> файлы по времени добавления."""
    tree = []
    if os.path.isdir(PICTURES):
        for day in sorted(os.listdir(PICTURES), reverse=True):
            folder = os.path.join(PICTURES, day)
            if not os.path.isdir(folder):
                continue
            items = []
            for name in sorted(os.listdir(folder)):
                full = os.path.join(folder, name)
                if os.path.isfile(full):
                    items.append({
                        "name": name,
                        "path": day + '/' + name,
                        "url": '/pictures/' + day + '/' + name,
                        "size": os.path.getsize(full),
                    })
            tree.append({"date": day, "count": len(items), "files": items})
    return jsonify(tree)


if __name__ == '__main__':
    os.makedirs(PICTURES, exist_ok=True)
    for path in (TASKS_FILE, CATS_FILE, JOURNAL_FILE):
        if not os.path.exists(path):
            write_json(path, [])
    print("Сервер запущен: http://localhost:5000")
    print("Задачи -> task.json | Категории -> categories.json | Журнал -> journal.json")
    print("Фото -> pictures/ГГГГ-ММ-ДД/ЧЧ-ММ-СС-ммм__имя.jpg")
    app.run(port=5000, debug=True, threaded=True)