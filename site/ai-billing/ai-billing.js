// Калькулятор счёта на странице /ai-billing/.
// Формула: сумма счёта = счёт поставщика в рублях × (1 + ставка).
// Ставка читается из разметки: data-rate у [data-calc], в процентах.
// Сумма и курс по умолчанию — значения полей в index.html. Чтобы изменить цену, правьте только index.html:
// scripts/validate_site.py проверит, что пример в таблице и тексты совпадают со ставкой.
(() => {
  const calc = document.querySelector("[data-calc]");
  if (!calc) return;

  const serviceRate = Number(calc.dataset.rate) / 100;
  if (!Number.isFinite(serviceRate) || serviceRate <= 0) return;

  const amountInput = calc.querySelector("[data-calc-amount]");
  const rangeInput = calc.querySelector("[data-calc-range]");
  const rateInput = calc.querySelector("[data-calc-rate]");
  const sendLink = calc.querySelector("[data-calc-send]");
  const supplierOutput = calc.querySelector("[data-calc-supplier]");
  const feeOutput = calc.querySelector("[data-calc-fee]");
  const totalOutput = calc.querySelector("[data-calc-total]");
  const perUsdOutput = calc.querySelector("[data-calc-per-usd]");
  if (!amountInput || !rangeInput || !rateInput) return;

  const wholeFormat = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
  const centsFormat = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const rateFormat = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 4 });
  const rubles = (value) => `${wholeFormat.format(value)} ₽`;
  const clamp = (value, min, max) => Math.min(Math.max(value, min), max);
  const decimal = (value) => Number(String(value).replace(/\s/g, "").replace(",", "."));
  // Сумму считаем в целых долларах. «6481,37» и «6481.37» округляем, «5,000» и «5 000» читаем как пять тысяч.
  const dollars = (value) => {
    const text = String(value).replace(/\s/g, "");
    const cents = text.match(/[.,](\d{1,2})$/);
    const whole = Number((cents ? text.slice(0, cents.index) : text).replace(/\D/g, ""));
    return cents ? Math.round(whole + Number(`0.${cents[1]}`)) : whole;
  };

  const amountMin = Number(amountInput.dataset.min) || 1;
  const amountMax = Number(amountInput.dataset.max) || Number.MAX_SAFE_INTEGER;
  const rangeMin = Number(rangeInput.min) || amountMin;
  const rangeMax = Number(rangeInput.max) || amountMax;
  const rateMin = Number(rateInput.dataset.min) || 1;
  const rateMax = Number(rateInput.dataset.max) || 1000;
  const validRate = (value) => Number.isFinite(value) && value >= rateMin && value <= rateMax;
  const sendBase = sendLink ? sendLink.getAttribute("href").split("?")[0] : "";

  const bill = (supplierRubles) => supplierRubles * (1 + serviceRate);

  let amount = clamp(dollars(amountInput.value) || rangeMin, amountMin, amountMax);
  let rate = decimal(rateInput.value);
  if (!validRate(rate)) return;

  const render = () => {
    // Счёт округляем до рубля, как в документах. Ставку показываем как разницу, чтобы строки сходились с итогом.
    const supplier = Math.round(amount * rate);
    const total = Math.round(bill(amount * rate));
    const fee = total - supplier;

    if (supplierOutput) supplierOutput.textContent = rubles(supplier);
    if (feeOutput) feeOutput.textContent = rubles(fee);
    if (totalOutput) totalOutput.textContent = rubles(total);
    if (perUsdOutput) perUsdOutput.textContent = `${centsFormat.format(bill(rate))} ₽`;

    if (sendLink && sendBase) {
      const message =
        `Здравствуйте! Хотим оплачивать ИИ-сервисы по счёту в рублях. ` +
        `Счета поставщиков: около ${wholeFormat.format(amount)} $ в месяц. ` +
        `По калькулятору на сайте выходит ${rubles(total)} при курсе ${rateFormat.format(rate)} ₽ за доллар.`;
      sendLink.href = `${sendBase}?text=${encodeURIComponent(message)}`;
    }
  };

  const syncRange = () => {
    rangeInput.value = String(clamp(amount, rangeMin, rangeMax));
  };

  // Пока человек печатает, поле не трогаем: пересчитываем только по осмысленному числу.
  amountInput.addEventListener("input", () => {
    const typed = dollars(amountInput.value);
    if (typed < amountMin) return;
    amount = clamp(typed, amountMin, amountMax);
    syncRange();
    render();
  });

  // После ухода из поля приводим значение к допустимому и расставляем пробелы между разрядами.
  amountInput.addEventListener("change", () => {
    const typed = dollars(amountInput.value);
    if (typed) amount = clamp(typed, amountMin, amountMax);
    amountInput.value = wholeFormat.format(amount);
    syncRange();
    render();
  });

  rangeInput.addEventListener("input", () => {
    amount = clamp(Number(rangeInput.value) || rangeMin, amountMin, amountMax);
    amountInput.value = wholeFormat.format(amount);
    render();
  });

  rateInput.addEventListener("input", () => {
    const typed = decimal(rateInput.value);
    if (!validRate(typed)) return;
    rate = typed;
    render();
  });

  // Недопустимый курс не принимаем: возвращаем в поле последний рабочий.
  rateInput.addEventListener("change", () => {
    const typed = decimal(rateInput.value);
    if (validRate(typed)) rate = typed;
    rateInput.value = rateFormat.format(rate);
    render();
  });

  amountInput.value = wholeFormat.format(amount);
  rateInput.value = rateFormat.format(rate);
  syncRange();
  render();
})();

// Прямые ссылки на ответы. Адрес вида /ai-billing/#faq-vat открывает нужный вопрос,
// а при раскрытии вопроса его адрес появляется в строке браузера: ссылку можно скопировать и переслать.
(() => {
  const answers = [...document.querySelectorAll(".ab-faq details[id]")];
  if (!answers.length) return;

  const openFromHash = () => {
    const target = answers.find((answer) => `#${answer.id}` === window.location.hash);
    if (!target) return;
    target.open = true;
    target.scrollIntoView();
  };

  answers.forEach((answer) => {
    answer.addEventListener("toggle", () => {
      if (answer.open && window.location.hash !== `#${answer.id}`) {
        window.history.replaceState(null, "", `#${answer.id}`);
      }
    });
  });

  window.addEventListener("hashchange", openFromHash);
  openFromHash();
})();
