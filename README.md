# Forma · REST API для конвертации файлов

Сервис работает локально. Откройте [веб-интерфейс](http://127.0.0.1:8765/) после запуска. Для демонстрации перетащите examples/orders.docx в окно, нажмите «Конвертировать» и скачайте PDF. Уберите документ кнопкой ×, выберите chart.png и преобразуйте его в JPEG. В режиме объединения добавьте orders.pdf и chart.pdf. Порядок меняется стрелками.

[Отчёт PDF](report.pdf) · [Редактируемый отчёт](report.docx) · [Примеры](examples/) · [Swagger UI](http://127.0.0.1:8765/docs) · [OpenAPI](http://127.0.0.1:8765/openapi.json)

## Установка и запуск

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

## Контракт HTTP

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

## Автотесты

В активированном окружении выполните

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Тесты используют временный каталог и запускают приложение внутри процесса. Для теста DOCX нужен LibreOffice. Файлы examples/orders.pdf и examples/chart.jpeg получены через REST API, для удобства им возвращены имена исходников. Проверка на Windows с Python 3.15 дала 13 успешных тестов. Dockerfile подготовлен, сборка контейнера отдельно не проверялась.
