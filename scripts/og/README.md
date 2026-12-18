# Картинки для превью ссылок

`ai-billing.html` — исходник картинки `site/assets/images/og-ai-billing.png` (1200×630). Её показывают мессенджеры и соцсети, когда кто-то отправляет ссылку на https://2brain.pro/ai-billing/.

Текст на картинке повторяет первый экран страницы. Если заголовок или тезисы на странице поменялись, поправьте их в `ai-billing.html` и пересоберите картинку из корня репозитория:

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars --force-device-scale-factor=1 --window-size=1200,630 --allow-file-access-from-files --virtual-time-budget=3000 --screenshot="$PWD/site/assets/images/og-ai-billing.png" "file://$PWD/scripts/og/ai-billing.html"
```

После пересборки запустите `python3 scripts/validate_site.py`: он проверит, что файл на месте и имеет размер 1200×630.

Так же собраны обложки для страниц `/ai-transformation/` и `/ai-solutions/`. Исходники лежат рядом (`ai-transformation.html`, `ai-solutions.html`), готовые файлы называются `og-ai-transformation.png` и `og-ai-solutions.png`. Команда та же, меняются только имя файла-исходника и имя картинки.

