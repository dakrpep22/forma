![Forma — конвертер документов и изображений](docs/cover.svg)

<p align="center">
  <a href="#start">Быстрый старт</a> ·
  <a href="#demo">Демонстрация</a> ·
  <a href="#api">REST API</a> ·
  <a href="#tests">Тесты</a> ·
  <a href="report.pdf">Отчёт PDF</a>
</p>

**Forma** конвертирует файлы на вашем компьютере. Перетащите документ в браузер или отправьте HTTP-запрос из своего приложения. В ответ вы получите ссылку на скачивание, которая действует один час.

| Задача | Вход | Результат |
|---|---|---|
| Экспорт документа | DOCX с текстом, таблицами и иллюстрациями | PDF |
| Смена формата изображения | PNG, JPEG или WebP | Любой другой формат из этих трёх |
| Пакетная обработка | От 2 до 10 файлов | ZIP с пронумерованными результатами |
| Объединение страниц | От 2 до 10 PDF | Один PDF в выбранном порядке |

<a id="demo"></a>
## Демонстрация

| Исходный [PNG](examples/chart.png) · 35 565 байт | Полученный [JPEG](examples/chart.jpeg) · 63 716 байт |
|:---:|:---:|
| ![Диаграмма до конвертации](examples/chart.png) | ![Та же диаграмма после конвертации](examples/chart.jpeg) |

Оба изображения имеют размер 1440 × 680 пикселей. На этой диаграмме PNG оказался компактнее благодаря большим однотонным областям.

**Проверка за минуту** после запуска

1. Откройте [конвертер](http://127.0.0.1:8765/) и перетащите [orders.docx](examples/orders.docx) в область загрузки.
2. Нажмите «Конвертировать» и сравните скачанный файл с [эталонным PDF](examples/orders.pdf). Проверьте кириллицу, таблицу и диаграмму.
3. Перейдите в «Объединить PDF», добавьте полученный документ и [chart.pdf](examples/chart.pdf). Стрелками выберите порядок страниц.

В [отчёте](report.pdf) есть результаты проверок и пример ошибки HTTP 415. Также доступны [версия Word](report.docx) и [все тестовые файлы](examples/).

<a id="start"></a>

## Установка и запуск

Клонируйте репозиторий из аккаунта с доступом или скачайте архив через **Code → Download ZIP**. Все команды ниже выполняются в папке проекта.

```bash
git clone https://github.com/dakrpep22/forma.git
cd forma
```

Для локального запуска установите Python 3.14 или 3.15 с pip и LibreOffice Writer. Команда soffice должна быть в PATH или в стандартной папке C:/Program Files/LibreOffice/program. На Windows распакуйте архив и запустите **start.cmd**. Потребуется интернет для установки зависимостей. Оставьте окно открытым. Для остановки нажмите Ctrl+C. При уже работающем сервере просто откройте ссылку выше.

Ручной запуск в PowerShell из папки проекта

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8765
```

Linux с установленными Python, venv и LibreOffice Writer

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8765
```

Docker включает Writer и шрифты. Команды для сборки и запуска из корня проекта

```bash
docker build -t forma .
docker run --rm -p 127.0.0.1:8765:8765 -e TTL_SECONDS=3600 forma
```

<a id="api"></a>
## REST API

[Интерактивная документация](http://127.0.0.1:8765/docs) · [Схема OpenAPI](http://127.0.0.1:8765/openapi.json) · [Состояние сервиса](http://127.0.0.1:8765/api/health)

Адрес сервера по умолчанию — http://127.0.0.1:8765. Все POST принимают multipart/form-data с Content-Length и выполняются синхронно. Допустимы DOCX → PDF и преобразования между разными форматами PNG, JPEG (JPG), WebP. В JPEG прозрачность заменяется белым фоном. Анимация и PDF с паролем не поддерживаются.

| Метод и путь | Параметры | Успех |
|---|---|---|
| POST /api/convert | file, format | 201, JSON со ссылкой |
| POST /api/batch | 2–10 полей files и общий format | 201, ссылка на ZIP |
| POST /api/merge | 2–10 полей files с PDF | 201, ссылка на объединённый PDF |
| GET /api/files/{key} | key равен id из ответа | 200, двоичные данные, Content-Disposition attachment |
| GET /api/health | без параметров | 200, status, libreoffice, ttl в секундах |

Если один из файлов не подходит, весь пакет отклоняется. Результаты в ZIP нумеруются по порядку загрузки. У объединённого PDF этот порядок определяет последовательность страниц.

### Примеры в PowerShell

```powershell
$url = "http://127.0.0.1:8765"
$r = curl.exe -s -F "file=@examples/orders.docx" -F "format=pdf" "$url/api/convert" | ConvertFrom-Json
curl.exe -f "$url$($r.download_url)" -o result.pdf
curl.exe -F "file=@examples/chart.png" -F "format=jpeg" "$url/api/convert"
curl.exe -F "file=@examples/chart.jpeg" -F "format=png" "$url/api/convert"
curl.exe -F "files=@examples/chart.png" -F "files=@examples/chart.jpeg" -F "format=webp" "$url/api/batch"
curl.exe -F "files=@examples/orders.pdf" -F "files=@examples/chart.pdf" "$url/api/merge"
curl.exe -i -F "file=@examples/wrong.txt" -F "format=png" "$url/api/convert"
```

Пример HTTP 201 для DOCX. При каждом запросе создаётся новый id. Скачивайте по download_url из текущего ответа.

```json
{
  "id": "6773ff40816c415789c867c4ddb685b7",
  "filename": "forma-01.pdf",
  "bytes": 117671,
  "expires_in": 3600,
  "download_url": "/api/files/6773ff40816c415789c867c4ddb685b7"
}
```

Пример HTTP 415 для wrong.txt

```json
{"detail":"Файл №1. Доступны DOCX → PDF и смена формата между PNG, JPEG и WebP."}
```

Ошибки возвращают JSON с полем detail. 400 означает неверное число файлов, 404 — неизвестный или истёкший id, 411 — нет длины запроса, 413 — превышен лимит, 415 — неподдерживаемый формат, 422 — пустые, повреждённые или неполные данные. При 429 повторите запрос позже, при 503 проверьте установку Writer, при 504 конвертация DOCX превысила 60 секунд.

## Хранение и ограничения

До 25 МиБ входных файлов суммарно, 24 Мп на изображение, 100 МиБ распакованного DOCX, две одновременные операции на процесс. Исходники во временной папке удаляются при завершении обработки. Результаты находятся в .results. Переменная TTL_SECONDS задаёт срок доступа в секундах, по умолчанию 3600. Фоновая очистка запускается при старте и затем с интервалом до минуты. При выключенном сервере очистка возобновляется при следующем запуске.

Учебная конфигурация рассчитана на локальные доверенные файлы. Ссылка доступна любому, кто знает id. Перед публичным размещением нужны аутентификация, изоляция конвертеров, ограничения памяти, диска и частоты запросов. Вёрстка DOCX может зависеть от доступных шрифтов. Swagger UI загружает ресурсы из CDN.

<a id="tests"></a>
## Автотесты

В активированном окружении выполните

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Тесты используют временный каталог и запускают приложение внутри процесса. Для теста DOCX нужен LibreOffice. Файлы examples/orders.pdf и examples/chart.jpeg получены через REST API, для удобства им возвращены имена исходников. Проверка на Windows с Python 3.15 дала 13 успешных тестов. Dockerfile подготовлен, сборка контейнера отдельно не проверялась.
