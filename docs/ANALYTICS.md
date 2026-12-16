# Аналитика сайта

Код: `site/analytics.js`. Счётчик Метрики: 115116632. GA4: ресурс «2brain.pro» (аккаунт «2BRAIN»), G-ZXEX1T8ZN5. ID счётчиков заданы константами `YM_ID` (Яндекс Метрика) и `GA_ID` (Google Analytics 4) в начале файла. Скрипт работает только на `2brain.pro` и `www.2brain.pro`. После смены кода поднимите `?v=` у подключения скрипта в обеих страницах.

CSP в `nginx/default.conf` разрешает только домены Яндекса и Google. Новый сторонний скрипт без правки CSP не заработает.

## События

Каждое событие уходит и в Метрику (`reachGoal`), и в GA4 (`event`). У всех есть параметр `page_type`: `home` или `ai_billing`.

| Событие | Когда | Параметры |
|---|---|---|
| `lead_telegram_click` | **Главная цель.** Клик на любую ссылку t.me | `location`: header, diagnostic_dialog, calculator, hero, contact… Для калькулятора ещё `amount_usd`, `total_rub` |
| `diagnostic_open` | Открыто окно диагностики | `location`: header, top, diagnostic-prompt, diagnostic |
| `diagnostic_close` | Окно закрыто | `lead`: telegram или none, `seconds` |
| `product_open` | Открыта карточка продукта | `product` |
| `product_switch` | Листание продуктов | `product`, `direction` |
| `product_link_click` | Переход на сайт продукта | `product`, `host` |
| `case_open` / `phase_toggle` | Раскрыт кейс / фаза | `case`; `phase`, `state` |
| `faq_open` | Раскрыт вопрос на /ai-billing/ | `question` |
| `calc_used` | Первое действие с калькулятором | `amount_usd` |
| `nav_click` | Внутренняя ссылка | `target`, `location` |
| `outbound_click` | Внешняя ссылка (не t.me) | `host`, `location` |
| `section_view` | Секция показана на экране (раз за визит) | `section` |
| `scroll_depth` | 25, 50, 75, 100% страницы | `percent` |
| `menu_toggle` | Мобильное меню | `state` |

## Цели в Метрике (тип «JavaScript-событие»)

Идентификатор цели равен имени события. Минимум: `lead_telegram_click` (целевая), `diagnostic_open`, `diagnostic_close`, `product_link_click`, `calc_used`, `scroll_depth`, `faq_open`.

Воронка главной: `diagnostic_open` → `lead_telegram_click`. Воронка /ai-billing/: `calc_used` → `lead_telegram_click`.

## GA4

Аккаунт «2BRAIN», ресурс «2brain.pro», поток `https://2brain.pro`, Measurement ID `G-ZXEX1T8ZN5`. Передача данных Google (продукты, моделирование, поддержка, рекомендации) выключена. В улучшенной статистике отключены «изменения страниц по истории браузера»: якорные переходы не считаются просмотрами.

Созданы пользовательские параметры события: `location`, `section`, `product`, `page_type`.

Осталось после первого боевого события: в «События» отметить `lead_telegram_click` как ключевое. Раньше нельзя: GA4 показывает в списке только события, которые уже приходили. По желанию добавьте параметры `case`, `question`, `lead`, `percent`, `state`, `direction`.
