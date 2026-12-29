from flask import Flask, jsonify, request, send_file, send_from_directory, g
from werkzeug.utils import secure_filename
from functools import wraps
from datetime import datetime, timedelta
import json
import os
import re
import secrets
import threading
import uuid

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
app.config['MAX_CONTENT_LENGTH'] = 128 * 1024 * 1024

BASE = os.path.dirname(os.path.abspath(__file__))
TASKS_FILE = os.path.join(BASE, 'task.json')
CATS_FILE = os.path.join(BASE, 'categories.json')
JOURNAL_FILE = os.path.join(BASE, 'journal.json')
PROJECT_FILE = os.path.join(BASE, 'project.json')
PICTURES = os.path.join(BASE, 'pictures')
PASS_FILE = os.path.join(BASE, 'passwords')
AUDIT_FILE = os.path.join(BASE, 'logs')

COOKIE = 'tracker_session'
SESSION_TTL = timedelta(days=7)
DEFAULT_PROJECT = {"name": "Зимние работы 26–27"}
ALLOWED_EXT = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'}

SESSIONS = {}
FAILS = {}
LOCK = threading.Lock()
AUDIT_LOCK = threading.Lock()

DEMO_CATS = ['Уборка и расчистка', 'Обогрев и коммуникации', 'Транспорт и техника', 'Склад и запасы']
DEMO_TASKS = [
    {"id": 1, "category": "Уборка и расчистка", "title": "Очистка крыши от снега и наледи", "progress": 80, "dueDate": "2027-01-15", "photos": []},
    {"id": 2, "category": "Уборка и расчистка", "title": "Посыпка дорожек противогололёдными материалами", "progress": 100, "dueDate": "2026-12-20", "photos": []},
    {"id": 3, "category": "Обогрев и коммуникации", "title": "Проверка и утепление наружных труб", "progress": 45, "dueDate": "2027-02-01", "photos": []},
    {"id": 4, "category": "Транспорт и техника", "title": "Замена шин на зимние и проверка АКБ", "progress": 100, "dueDate": "2026-11-30", "photos": []},
    {"id": 5, "category": "Склад и запасы", "title": "Закупка реагентов и соли на сезон", "progress": 60, "dueDate": "2026-12-10", "photos": []},
]
DEMO_JOURNAL = [
    {"id": 1, "date": "2026-11-28", "topic": "Приёмка техники перед сезоном", "text": "Осмотрено 4 единицы: трактор МТЗ, погрузчик, самосвал, снегоуборщик.\nЗаменены АКБ на самосвале и снегоуборщике, залит антифриз -40.\nШины зимние поставлены на все машины, давление проверено.\nЗамечание: течь гидравлики на погрузчике — заявка в ремонтную службу, срок 05.12.", "photos": []},
    {"id": 2, "date": "2026-12-11", "topic": "Первый снегопад — выезд бригады", "text": "Снегопад с 04:20, к 07:00 выпало 6 см.\nБригада 5 человек вышла в 05:40. Отработаны: главный въезд, парковка, пешеходные дорожки к корпусам А и Б.\nРасход смеси — 320 кг. Полная расчистка завершена к 09:15.\nЗамечание: не хватает лопат с широким полотном, заказать 6 шт.", "photos": []},
    {"id": 3, "date": "2026-12-22", "topic": "Порыв трубы на наружной линии", "text": "06:50 — падение давления в контуре отопления корпуса А.\nПорыв на участке между колодцами К2 и К3, длина разрыва 40 см.\nОтключено в 07:10, хомут установлен к 11:30, подача восстановлена в 13:05.\nПостоянный ремонт с заменой участка и утеплением — до 15.01.", "photos": []},
    {"id": 4, "date": "2026-12-29", "topic": "Итоги недели 22–29 декабря", "text": "Кровля корпуса А очищена на 80%, корпус Б — доступ ограничен наледью.\nПосыпка дорожек выполняется по графику, расход в норме.\nУтепление наружных труб — 45%, мешают морозы ниже -22.\nНа неделю 30.12–05.01: завершить водостоки корпуса Б, закрыть порыв на К2–К3, добрать реагенты до 6 т.", "photos": []},
]


# ---------- файлы ----------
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


def client_ip():
    fwd = request.headers.get('X-Forwarded-For', '')
    if fwd:
        return fwd.split(',')[0].strip()
    return request.headers.get('X-Real-IP') or request.remote_addr or '—'


def record(action, details=None, who=None):
    entry = {
        "время": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        "ip": client_ip(),
        "участник": who or getattr(g, 'actor', None) or '—',
        "действие": action,
        "подробности": details if details is not None else {},
        "метод": request.method,
        "путь": request.path,
        "устройство": request.headers.get('User-Agent', '')[:220],
    }
    line = json.dumps(entry, ensure_ascii=False)
    with AUDIT_LOCK:
        try:
            if os.path.exists(AUDIT_FILE) and os.path.getsize(AUDIT_FILE) > 5 * 1024 * 1024:
                os.replace(AUDIT_FILE, AUDIT_FILE + '.1')
            with open(AUDIT_FILE, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
        except OSError:
            pass


# ---------- доступ ----------
def load_passwords():
    items = []
    try:
        with open(PASS_FILE, 'r', encoding='utf-8') as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith('#'):
                    continue
                if ':' in line:
                    label, pwd = line.split(':', 1)
                    label, pwd = label.strip(), pwd.strip()
                else:
                    label, pwd = 'участник', line
                if pwd:
                    items.append((label or 'участник', pwd))
    except OSError:
        pass
    return items


def current_session():
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    with LOCK:
        s = SESSIONS.get(token)
        if not s:
            return None
        if datetime.now() - s['created'] > SESSION_TTL:
            SESSIONS.pop(token, None)
            return None
        return s


def require_auth(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        s = current_session()
        if not s:
            record('Отказ в доступе', {"причина": "нет действующего сеанса"}, who='—')
            return jsonify({"error": "Требуется вход"}), 401
        g.actor = s['label']
        return fn(*a, **kw)
    return wrapper


def throttled(ip):
    now = datetime.now()
    with LOCK:
        hits = [t for t in FAILS.get(ip, []) if (now - t).total_seconds() < 60]
        FAILS[ip] = hits
        if len(hits) >= 6:
            wait_s = int(60 - (now - hits[0]).total_seconds()) + 1
            return max(wait_s, 1)
    return 0


def mark_fail(ip):
    with LOCK:
        FAILS.setdefault(ip, []).append(datetime.now())


@app.after_request
def no_cache(resp):
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@app.route('/')
def index():
    return send_file(os.path.join(BASE, 'index.html'))


@app.route('/api/session', methods=['GET'])
def session_state():
    s = current_session()
    if not s:
        return jsonify({"authenticated": False})
    g.actor = s['label']
    return jsonify({"authenticated": True, "label": s['label'], "ip": client_ip()})


@app.route('/api/login', methods=['POST'])
def login():
    ip = client_ip()
    wait_s = throttled(ip)
    if wait_s:
        record('Вход заблокирован по частоте попыток', {"пауза_сек": wait_s}, who='—')
        return jsonify({"error": f"Слишком много попыток. Повторите через {wait_s} с."}), 429

    data = request.get_json(silent=True) or {}
    pwd = str(data.get('password', ''))
    entries = load_passwords()
    if not entries:
        record('Вход невозможен: список паролей пуст', who='—')
        return jsonify({"error": "Доступ не настроен. Обратитесь к администратору."}), 503

    matched = None
    for label, candidate in entries:
        if secrets.compare_digest(candidate, pwd):
            matched = label
            break

    if not matched:
        mark_fail(ip)
        record('Неудачная попытка входа', {"длина_пароля": len(pwd)}, who='—')
        return jsonify({"error": "Неверный пароль."}), 401

    token = secrets.token_urlsafe(32)
    with LOCK:
        SESSIONS[token] = {"label": matched, "created": datetime.now(), "ip": ip}
        FAILS.pop(ip, None)
    g.actor = matched
    record('Вход выполнен', {"участник": matched})
    resp = jsonify({"ok": True, "label": matched, "ip": ip})
    resp.set_cookie(COOKIE, token, max_age=int(SESSION_TTL.total_seconds()),
                    httponly=True, samesite='Lax', path='/')
    return resp


@app.route('/api/logout', methods=['POST'])
def logout():
    s = current_session()
    token = request.cookies.get(COOKIE)
    if s:
        g.actor = s['label']
        record('Выход из трекера')
    with LOCK:
        SESSIONS.pop(token, None)
    resp = jsonify({"ok": True})
    resp.delete_cookie(COOKIE, path='/')
    return resp


@app.route('/api/activity', methods=['POST'])
@require_auth
def activity():
    data = request.get_json(silent=True) or {}
    action = str(data.get('action', '')).strip()[:120]
    if action:
        record(action, data.get('details'))
    return jsonify({"ok": True})


# ---------- сравнение состояний ----------
def index_by_id(items):
    out = {}
    for it in items:
        if isinstance(it, dict):
            try:
                out[int(it.get('id', 0))] = it
            except (TypeError, ValueError):
                continue
    return out


def diff_tasks(old, new):
    om, nm = index_by_id(old), index_by_id(new)
    for tid, t in nm.items():
        if tid not in om:
            record('Создана задача', {"id": tid, "категория": t.get('category'), "задача": t.get('title'),
                                       "прогресс": t.get('progress'), "срок": t.get('dueDate'),
                                       "фото": len(t.get('photos') or [])})
            continue
        o = om[tid]
        changes = {}
        for k, label in (('title', 'задача'), ('category', 'категория'), ('progress', 'прогресс'), ('dueDate', 'срок')):
            if o.get(k) != t.get(k):
                changes[label] = {"было": o.get(k), "стало": t.get(k)}
        op, np = len(o.get('photos') or []), len(t.get('photos') or [])
        if op != np:
            changes['фото'] = {"было": op, "стало": np}
        if changes:
            record('Изменена задача', {"id": tid, "задача": t.get('title'), "изменения": changes})
    for tid, o in om.items():
        if tid not in nm:
            record('Удалена задача', {"id": tid, "категория": o.get('category'), "задача": o.get('title'),
                                       "фото": len(o.get('photos') or [])})


def diff_journal(old, new):
    om, nm = index_by_id(old), index_by_id(new)
    for eid, e in nm.items():
        if eid not in om:
            record('Создана запись журнала', {"id": eid, "дата": e.get('date'), "тема": e.get('topic'),
                                               "знаков": len(e.get('text') or ''), "фото": len(e.get('photos') or [])})
            continue
        o = om[eid]
        changes = {}
        for k, label in (('date', 'дата'), ('topic', 'тема')):
            if o.get(k) != e.get(k):
                changes[label] = {"было": o.get(k), "стало": e.get(k)}
        if (o.get('text') or '') != (e.get('text') or ''):
            changes['текст'] = {"знаков_было": len(o.get('text') or ''), "знаков_стало": len(e.get('text') or '')}
        op, np = len(o.get('photos') or []), len(e.get('photos') or [])
        if op != np:
            changes['фото'] = {"было": op, "стало": np}
        if changes:
            record('Изменена запись журнала', {"id": eid, "дата": e.get('date'), "тема": e.get('topic'), "изменения": changes})
    for eid, o in om.items():
        if eid not in nm:
            record('Удалена запись журнала', {"id": eid, "дата": o.get('date'), "тема": o.get('topic'),
                                               "фото": len(o.get('photos') or [])})


def diff_categories(old, new):
    os_, ns_ = set(map(str, old)), set(map(str, new))
    for c in sorted(ns_ - os_):
        record('Создана категория', {"категория": c})
    for c in sorted(os_ - ns_):
        record('Удалена или переименована категория', {"категория": c})


# ---------- данные ----------
@app.route('/api/tasks', methods=['GET'])
@require_auth
def get_tasks():
    return jsonify(read_json(TASKS_FILE, []))


@app.route('/api/tasks', methods=['POST'])
@require_auth
def set_tasks():
    data = request.get_json(silent=True)
    if not isinstance(data, list):
        return jsonify({"error": "expected list"}), 400
    old = read_json(TASKS_FILE, [])
    diff_tasks(old, data)
    write_json(TASKS_FILE, data)
    return jsonify({"status": "ok"})


@app.route('/api/categories', methods=['GET'])
@require_auth
def get_categories():
    return jsonify(read_json(CATS_FILE, []))


@app.route('/api/categories', methods=['POST'])
@require_auth
def set_categories():
    data = request.get_json(silent=True)
    if not isinstance(data, list):
        return jsonify({"error": "expected list"}), 400
    old = read_json(CATS_FILE, [])
    diff_categories(old, data)
    write_json(CATS_FILE, data)
    return jsonify({"status": "ok"})


@app.route('/api/journal', methods=['GET'])
@require_auth
def get_journal():
    return jsonify(read_json(JOURNAL_FILE, []))


@app.route('/api/journal', methods=['POST'])
@require_auth
def set_journal():
    data = request.get_json(silent=True)
    if not isinstance(data, list):
        return jsonify({"error": "expected list"}), 400
    old = read_json(JOURNAL_FILE, [])
    diff_journal(old, data)
    write_json(JOURNAL_FILE, data)
    return jsonify({"status": "ok"})


@app.route('/api/project', methods=['GET'])
@require_auth
def get_project():
    data = read_json(PROJECT_FILE, DEFAULT_PROJECT)
    if not isinstance(data, dict) or not str(data.get('name', '')).strip():
        data = dict(DEFAULT_PROJECT)
    return jsonify({"name": str(data['name'])})


@app.route('/api/project', methods=['POST'])
@require_auth
def set_project():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "expected object"}), 400
    name = str(data.get('name', '')).strip()[:80]
    if not name:
        return jsonify({"error": "empty name"}), 400
    old = read_json(PROJECT_FILE, DEFAULT_PROJECT)
    old_name = str(old.get('name', '')) if isinstance(old, dict) else ''
    if old_name != name:
        record('Проект переименован', {"было": old_name, "стало": name})
    write_json(PROJECT_FILE, {"name": name})
    return jsonify({"status": "ok", "name": name})


# ---------- фотографии ----------
def safe_rel(path):
    if not path:
        return None
    rel = str(path).replace('\\', '/').lstrip('/')
    if rel.startswith('pictures/'):
        rel = rel[len('pictures/'):]
    full = os.path.normpath(os.path.join(PICTURES, rel))
    if not full.startswith(PICTURES + os.sep) and full != PICTURES:
        return None
    return full


def token_of(value):
    return re.sub(r'[^0-9A-Za-z_-]', '', str(value or ''))[:24]


@app.route('/pictures/<path:filename>')
@require_auth
def pictures(filename):
    return send_from_directory(PICTURES, filename, conditional=True)


@app.route('/api/photos', methods=['POST'])
@require_auth
def upload_photos():
    files = request.files.getlist('files')
    if not files:
        return jsonify({"error": "no files"}), 400

    task_id = token_of(request.form.get('task'))
    entry_id = token_of(request.form.get('entry'))
    owner = ('t' + task_id + '_') if task_id else (('e' + entry_id + '_') if entry_id else '')
    owner_kind = 'задача' if task_id else ('журнал' if entry_id else '—')
    owner_id = task_id or entry_id or '—'

    os.makedirs(PICTURES, exist_ok=True)
    saved = []
    for f in files:
        original = f.filename or 'photo.jpg'
        ext = os.path.splitext(original)[1].lower()
        if ext not in ALLOWED_EXT:
            ext = '.jpg'
        stem = (secure_filename(os.path.splitext(original)[0]) or 'photo')[:60]

        now = datetime.now()
        day = now.strftime('%Y-%m-%d')
        clock = now.strftime('%H-%M-%S') + '-%03d' % (now.microsecond // 1000)
        folder = os.path.join(PICTURES, day)
        os.makedirs(folder, exist_ok=True)

        prefix = clock + '__' + owner
        name = prefix + stem + ext
        full = os.path.join(folder, name)
        while os.path.exists(full):
            name = prefix + stem + '_' + uuid.uuid4().hex[:4] + ext
            full = os.path.join(folder, name)

        f.save(full)
        rel = day + '/' + name
        size = os.path.getsize(full)
        saved.append({"id": 'p' + uuid.uuid4().hex[:10], "name": original, "url": '/pictures/' + rel,
                      "path": rel, "added": int(now.timestamp() * 1000), "size": size, "local": False})
        record('Добавлена фотография', {"владелец": owner_kind, "id": owner_id, "файл": rel, "байт": size})

    return jsonify(saved)


@app.route('/api/photos/delete', methods=['POST'])
@require_auth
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
                record('Удалена фотография', {"файл": str(p)})
                folder = os.path.dirname(full)
                if folder.startswith(PICTURES) and not os.listdir(folder):
                    os.rmdir(folder)
            except OSError:
                pass
    return jsonify({"status": "ok", "removed": removed})


@app.route('/api/photos/index', methods=['GET'])
@require_auth
def photos_index():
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
                    items.append({"name": name, "path": day + '/' + name, "url": '/pictures/' + day + '/' + name,
                                  "size": os.path.getsize(full),
                                  "owner": 'task' if '__t' in name else ('journal' if '__e' in name else '')})
            tree.append({"date": day, "count": len(items), "files": items})
    return jsonify(tree)


def bootstrap():
    os.makedirs(PICTURES, exist_ok=True)
    if not os.path.exists(PASS_FILE):
        with open(PASS_FILE, 'w', encoding='utf-8') as f:
            f.write('# Один пароль на строку. Формат: метка:пароль (метка видна в журнале действий)\n')
            f.write('admin:winter2627\n')
        print('Создан файл passwords. Пароль по умолчанию: winter2627 — смените его.')
    if not os.path.exists(TASKS_FILE):
        write_json(TASKS_FILE, DEMO_TASKS)
    if not os.path.exists(CATS_FILE):
        write_json(CATS_FILE, DEMO_CATS)
    if not os.path.exists(JOURNAL_FILE):
        now = int(datetime.now().timestamp() * 1000)
        write_json(JOURNAL_FILE, [dict(e, created=now, updated=now) for e in DEMO_JOURNAL])
    if not os.path.exists(PROJECT_FILE):
        write_json(PROJECT_FILE, DEFAULT_PROJECT)


if __name__ == '__main__':
    bootstrap()
    print('Сервер запущен: http://localhost:5000')
    print('Данные: task.json · categories.json · journal.json · project.json')
    print('Фотографии: pictures/ГГГГ-ММ-ДД/ЧЧ-ММ-СС-ммм__t<id>|e<id>_имя.jpg')
    print('Журнал действий: logs')
    app.run(port=5000, debug=True, threaded=True)