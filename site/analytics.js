// Аналитика 2brain.pro: Яндекс Метрика + Google Analytics 4.
// Одна функция track() шлёт событие в оба счётчика. Все обработчики вешаются на document,
// поэтому разметку страниц менять не нужно. Главная цель — lead_telegram_click.
// Полный список событий и целей: docs/ANALYTICS.md.
(() => {
  const YM_ID = 115116632; // номер счётчика Метрики, 0 — выключен
  const GA_ID = "G-ZXEX1T8ZN5"; // GA4 Measurement ID, пустая строка — выключен
  // Статистику собираем только с боевого домена: на превью и localhost счётчики молчат.
  if (!/^(www\.)?2brain\.pro$/.test(location.hostname)) return;

  const pageType = location.pathname.startsWith("/ai-billing") ? "ai_billing" : "home";
  const clip = (value, max = 80) => String(value ?? "").replace(/\s+/g, " ").trim().slice(0, max);

  if (YM_ID) {
    window.ym =
      window.ym ||
      function () {
        (window.ym.a = window.ym.a || []).push(arguments);
      };
    window.ym.l = Date.now();
    const tag = document.createElement("script");
    tag.async = true;
    tag.src = "https://mc.yandex.ru/metrika/tag.js";
    document.head.appendChild(tag);
    // trackHash выключен: якорные переходы по странице считаем своими событиями, а не «просмотрами».
    window.ym(YM_ID, "init", {
      clickmap: true,
      trackLinks: true,
      accurateTrackBounce: true,
      webvisor: true
    });
  }

  if (GA_ID) {
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () {
      window.dataLayer.push(arguments);
    };
    window.gtag("js", new Date());
    window.gtag("config", GA_ID);
    const tag = document.createElement("script");
    tag.async = true;
    tag.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(GA_ID)}`;
    document.head.appendChild(tag);
  }

  const track = (name, params = {}) => {
    const payload = { page_type: pageType, ...params };
    if (YM_ID) window.ym(YM_ID, "reachGoal", name, payload);
    if (GA_ID) window.gtag("event", name, payload);
  };

  // Где на странице находится элемент: шапка, подвал или id/класс ближайшей секции.
  const where = (element) => {
    if (element.closest(".site-header")) return "header";
    if (element.closest(".site-footer")) return "footer";
    if (element.closest("[data-diagnostic-dialog]")) return "diagnostic_dialog";
    if (element.closest("[data-product-dialog]")) return "product_dialog";
    if (element.closest("[data-calc]")) return "calculator";
    const section = element.closest("section");
    return section ? section.id || section.classList[0] || "section" : "page";
  };

  let diagnosticOpenedAt = 0;
  let diagnosticLeadSent = false;
  let currentProduct = "";
  const productTitles = { AIRIS: "airis", "ГРАФ": "graf", "Астра": "astra", Tutor: "tutor" };

  document.addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;

    const diagnostic = target.closest("[data-open-diagnostic]");
    if (diagnostic) {
      diagnosticOpenedAt = Date.now();
      diagnosticLeadSent = false;
      track("diagnostic_open", { location: where(diagnostic) });
      return;
    }

    const productEntry = target.closest("[data-open-product]");
    if (productEntry) {
      currentProduct = productEntry.dataset.openProduct;
      track("product_open", { product: currentProduct });
      return;
    }
    if (target.closest("[data-product-prev], [data-product-next]")) {
      const direction = target.closest("[data-product-prev]") ? "prev" : "next";
      window.setTimeout(() => {
        currentProduct = productTitles[clip(document.querySelector("[data-product-title]")?.textContent)] || currentProduct;
        track("product_switch", { direction, product: currentProduct });
      }, 0);
      return;
    }

    const link = target.closest("a[href]");
    if (link) {
      const url = new URL(link.href, location.href);
      if (url.hostname === "t.me") {
        const place = where(link);
        if (place === "diagnostic_dialog") diagnosticLeadSent = true;
        const params = { location: place };
        if (place === "calculator") {
          params.amount_usd = clip(document.querySelector("[data-calc-amount]")?.value, 12);
          params.total_rub = clip(document.querySelector("[data-calc-total]")?.textContent, 16);
        }
        track("lead_telegram_click", params);
        return;
      }
      if (link.matches("[data-product-link]")) {
        track("product_link_click", { product: currentProduct, host: url.hostname });
        return;
      }
      if (url.hostname !== location.hostname) {
        track("outbound_click", { host: url.hostname, location: where(link) });
        return;
      }
      if (link.closest(".skip-link")) return;
      track("nav_click", {
        target: clip(url.pathname === location.pathname ? url.hash || "#" : url.pathname + url.hash),
        location: where(link)
      });
      return;
    }

    const phase = target.closest(".phase-head");
    if (phase) {
      const item = phase.closest("[data-phase]");
      // Класс is-active меняет script.js в этом же клике, поэтому читаем его после него.
      window.setTimeout(() => {
        track("phase_toggle", {
          phase: clip(phase.querySelector(".phase-index")?.textContent, 20),
          state: item?.classList.contains("is-active") ? "open" : "close"
        });
      }, 0);
      return;
    }

    if (target.closest(".menu-toggle")) {
      window.setTimeout(() => {
        track("menu_toggle", { state: document.body.classList.contains("menu-open") ? "open" : "close" });
      }, 0);
    }
  });

  // Открытие кейса или вопроса. Событие toggle не всплывает, поэтому слушаем в фазе перехвата.
  document.addEventListener(
    "toggle",
    (event) => {
      const item = event.target;
      if (!(item instanceof HTMLDetailsElement) || !item.open) return;
      const title = clip(item.querySelector("summary h3")?.textContent);
      if (item.hasAttribute("data-case")) track("case_open", { case: title });
      else if (item.closest(".ab-faq")) track("faq_open", { question: item.id || title });
    },
    true
  );

  // Закрытие окна диагностики без перехода в Telegram — потерянный шаг воронки.
  document.querySelector("[data-diagnostic-dialog]")?.addEventListener("close", () => {
    track("diagnostic_close", {
      lead: diagnosticLeadSent ? "telegram" : "none",
      seconds: Math.round((Date.now() - diagnosticOpenedAt) / 1000)
    });
  });

  // Калькулятор оплаты ИИ-сервисов: первое действие за визит.
  document.querySelector("[data-calc]")?.addEventListener(
    "input",
    () => track("calc_used", { amount_usd: clip(document.querySelector("[data-calc-amount]")?.value, 12) }),
    { once: true }
  );

  // До каких секций дочитали. Каждая секция с id — один раз за визит.
  if ("IntersectionObserver" in window) {
    const seen = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          seen.unobserve(entry.target);
          track("section_view", { section: entry.target.id });
        });
      },
      { threshold: 0.35 }
    );
    document.querySelectorAll("main section[id]").forEach((section) => seen.observe(section));
  }

  // Глубина прокрутки: 25, 50, 75 и 100% страницы.
  const depths = [25, 50, 75, 100];
  const onScroll = () => {
    const page = document.documentElement;
    const percent = ((window.scrollY + window.innerHeight) / page.scrollHeight) * 100;
    while (depths.length && percent >= depths[0] - 1) track("scroll_depth", { percent: depths.shift() });
    if (!depths.length) window.removeEventListener("scroll", onScroll);
  };
  window.addEventListener("scroll", onScroll, { passive: true });
})();
