<?php
header('Content-Type: application/json');

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    echo json_encode(['error' => 'Метод не разрешен']);
    exit;
}

$projectsDir = __DIR__ . '/projects/';
$imagesDir = __DIR__ . '/images/';
$jsonFile = __DIR__ . '/projects.json';

// Создаем папки, если их нет
if (!is_dir($projectsDir)) mkdir($projectsDir, 0755, true);
if (!is_dir($imagesDir)) mkdir($imagesDir, 0755, true);

// Санитизация ID (только латиница, цифры, дефис и подчеркивание)
$id = preg_replace('/[^a-z0-9_-]/i', '', $_POST['id'] ?? '');
if (!$id) {
    http_response_code(400);
    echo json_encode(['error' => 'Некорректный ID проекта']);
    exit;
}

// Обработка HTML файла
if (isset($_FILES['html_file']) && $_FILES['html_file']['error'] === UPLOAD_ERR_OK) {
    $htmlContent = file_get_contents($_FILES['html_file']['tmp_name']);
    file_put_contents($projectsDir . $id . '.html', $htmlContent);
} else {
    http_response_code(400);
    echo json_encode(['error' => 'Не загружен HTML файл']);
    exit;
}

// Обработка изображения
$imagePath = '';
if (isset($_FILES['image_file']) && $_FILES['image_file']['error'] === UPLOAD_ERR_OK) {
    $tmpName = $_FILES['image_file']['tmp_name'];
    $ext = strtolower(pathinfo($_FILES['image_file']['name'], PATHINFO_EXTENSION) ?: 'jpg');
    $imageFileName = $id . '.' . $ext;
    if (move_uploaded_file($tmpName, $imagesDir . $imageFileName)) {
        $imagePath = 'images/' . $imageFileName;
    }
}

// Сбор данных для JSON
$newProject = [
    'id' => $id,
    'title' => $_POST['title'] ?? 'Без названия',
    'category' => $_POST['category'] ?? 'Разное',
    'type' => $_POST['type'] ?? 'sweater',
    'pattern' => 'stock',
    'palette' => array_map('trim', explode(',', $_POST['palette'] ?? '#3E3E3E, #E0A43B, #F2EAD9')),
    'yarn' => $_POST['yarn'] ?? 'Меринос aran',
    'gauge' => '18 п × 24 р / 10 см',
    'needles' => '4,5 мм',
    'size' => $_POST['size'] ?? 'S–XXL',
    'difficulty' => (int)($_POST['difficulty'] ?? 3),
    'hours' => (int)($_POST['hours'] ?? 20),
    'grams' => (int)($_POST['grams'] ?? 500),
    'date' => date('Y-m-d'),
    'status' => in_array($_POST['status'] ?? '', ['done', 'wip', 'plan']) ? $_POST['status'] : 'wip',
    'tags' => array_map('trim', explode(',', $_POST['tags'] ?? '')),
    'desc' => $_POST['desc'] ?? '',
    'note' => $_POST['note'] ?? 'Стирка 30°, сушить горизонтально.'
];

// Чтение и обновление projects.json
$projects = [];
if (file_exists($jsonFile)) {
    $projects = json_decode(file_get_contents($jsonFile), true) ?: [];
}

// Если проект с таким ID уже есть, обновляем его, иначе добавляем новый
$found = false;
foreach ($projects as &$p) {
    if ($p['id'] === $id) {
        $p = array_merge($p, $newProject);
        $found = true;
        break;
    }
}
if (!$found) {
    $projects[] = $newProject;
}

file_put_contents($jsonFile, json_encode($projects, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE));

echo json_encode(['success' => true, 'message' => 'Проект успешно добавлен!', 'image' => $imagePath]);
?>