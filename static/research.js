"use strict";

let labState = null;
let labTab = "summary";
let labGroupFilter = "changed";
let labSegment = "faculty";
let labTrialSort = "seed";
let labTrialPage = 0;

function studyNumber(value, places = 2) {
  return value.toLocaleString("ru-RU", { maximumFractionDigits: places });
}

function studyPercent(value, total) {
  if (!total) return "—";
  return studyNumber((100 * value) / total, 1) + "%";
}

function labDownload(kind, label) {
  return `<a class="outline" href="/studies/${labState.current.id}/${kind}">
    ${icon("download", 16)}${label}</a>`;
}

function researchTabs() {
  const tabs = [
    ["summary", "Сравнение"],
    ["samples", "Жеребьёвки"],
    ["limits", "Вместимость"],
    ["segments", "Состав потока"],
    ["proof", "Проверка охвата"],
  ];
  return `<div class="lab-tabs">${tabs
    .map(([key, label]) => button("lab-tab", label, "", key === labTab ? "current" : "", key))
    .join("")}</div>`;
}

async function researchPage() {
  labState = await api("study-view");
  labTab = "summary";
  return renderResearch();
}

function renderResearch() {
  const result = labState.report;
  const intro = title(
    "Исследование",
    D.term + " · Моделирование набора без изменения списков",
    button("lab-create", "Новый эксперимент", "plus"),
  );
  if (!result) {
    return (
      intro +
      panel(
        head("Сколько мест теряется при записи по очереди?") +
          `<p>Запустите эксперимент на поданных заявках. Система сравнит несколько случайных очередей с совместным распределением. Можно добавить виртуальные места в пределах вместимости залов.</p>` +
          button("lab-create", "Настроить эксперимент", "play", "soft"),
      )
    );
  }
  const choices = labState.history.map((x) => [
    x.id,
    "№ " + x.id + " · " + x.name + " · " + x.time,
  ]);
  return (
    intro +
    `<div class="tools study-actions">${select("labHistory", choices, labState.current.id)}
    ${button("print", "Печать", "printer", "outline")}
    ${labDownload("replay", "Протокол JSON")}</div>` +
    `<div class="stats">
      ${stat("Участники", num(result.baseline.applicants), "users")}
      ${stat("По очереди, среднее", studyNumber(result.sequential.mean), "shuffle", "purple")}
      ${stat("Совместно", num(result.baseline.enrolled), "check-check", "green")}
      ${stat("С резервом", num(result.scenario.enrolled), "layers", "amber")}
    </div>` +
    researchTabs() +
    `<div id="labContent">${researchContent()}</div>`
  );
}

function researchContent() {
  const data = labState.report;
  switch (labTab) {
    case "summary":
      return labOverview(data);
    case "samples":
      return labSamples(data);
    case "limits":
      return labCapacity(data);
    case "segments":
      return labCohorts(data);
    case "proof":
      return labProof(data);
  }
}

function renderGraph(data) {
  const max = Math.max(...data.histogram.map((bin) => bin.count));
  return `<div class="histogram" aria-label="Число повторов для каждого диапазона зачисленных">
    ${data.histogram
      .map((bin, i) => {
        const range = bin.from === bin.to ? String(bin.from) : bin.from + "–" + bin.to;
        return `<button type="button" class="bin" data-act="lab-bin" data-id="${i}"
         title="Зачислено ${range}. Повторов — ${bin.count}">
        <span class="column" style="height:${Math.max(1, (bin.count / max) * 78)}%"><b>${bin.count}</b></span>
        <span class="axis">${bin.from}</span></button>`;
      })
      .join("")}</div>
    <div class="chart-label">Нижняя граница интервала · число зачисленных</div>`;
}

function labOverview(data) {
  const { baseline, scenario, sequential } = data;
  const difference = baseline.enrolled - sequential.mean;
  const lift = baseline.enrolled - sequential.max;
  const summary = panel(
    head("Запись по очереди", badge(data.trials + " повторов", "purple")) +
      `<p>Высота столбца показывает, сколько очередей дало такой результат. Нажмите на столбец, чтобы увидеть номера жеребьёвок.</p>` +
      renderGraph(data) +
      `<div class="chart-foot">
    <span>Минимум<b>${num(sequential.min)}</b></span>
    <span>Медиана<b>${num(sequential.median)}</b></span>
    <span>Максимум<b>${num(sequential.max)}</b></span></div>`,
  );
  const insight = panel(
    head("Прирост охвата", tile("trending-up", "green")) +
      `<h3 class="big-value">+${studyNumber(difference)}</h3>
    <p>Дополнительных зачислений относительно средней очереди при исходных лимитах.</p>
    <div class="pair"><span>К лучшей очереди</span><b>+${num(lift)}</b></div>
    <div class="pair"><span>Мест добавлено в модели</span><b>${data.spent} из ${data.budget}</b></div>
    <div class="pair"><span>Без места в сценарии</span><b>${num(scenario.unassigned)}</b></div>` +
      button("lab-tab", "К расчёту резерва", "arrow-right", "soft", "limits"),
  );
  const row = (label, s) => [
    label,
    num(s.enrolled),
    studyPercent(s.enrolled, s.applicants),
    num(s.first),
    num(s.second),
    num(s.third),
    num(s.unassigned),
  ];
  const comparison = panel(
    head("Сравнение приоритетов") +
      table(
        ["Способ", "Зачислено", "Охват", "1-й выбор", "2-й выбор", "3-й выбор", "Без места"],
        [
          [
            "Очередь · среднее",
            studyNumber(sequential.mean),
            studyPercent(sequential.mean, baseline.applicants),
            studyNumber(data.first.mean),
            studyNumber(trialMean(data, "second")),
            studyNumber(trialMean(data, "third")),
            studyNumber(baseline.applicants - sequential.mean),
          ],
          row("Совместно", baseline),
          row("С резервом", scenario),
        ],
      ) +
      `<p>Охват рассчитан от всех заявок. Сравнение способов проводится на одинаковых исходных местах. Последняя строка показывает отдельный сценарий расширения.</p>`,
  );
  return `<div class="stack"><div class="dashboard">${summary}${insight}</div>${comparison}</div>`;
}

function trialMean(data, key) {
  return data.trialsData.reduce((sum, row) => sum + row[key], 0) / data.trials;
}

function labSamples(data) {
  const metric = (label, stats) => [
    label,
    ...["min", "p05", "median", "mean", "p95", "max", "sd"].map((k) => studyNumber(stats[k])),
  ];
  return `<div class="stack">${panel(
    head("Распределение результатов", labDownload("trials", "Повторы CSV")) +
      table(
        [
          "Показатель",
          "Мин.",
          "5-й процентиль",
          "Медиана",
          "Среднее",
          "95-й процентиль",
          "Макс.",
          "Станд. отклонение",
        ],
        [metric("Все зачисления", data.sequential), metric("Первый выбор", data.first)],
      ) +
      `<p>Числа жеребьёвки от ${data.seed} до ${data.seed + data.trials - 1}. Процентили рассчитаны по порядковым статистикам выборки. Диапазон описывает только проверенные перестановки.</p>`,
  )}
  ${panel(
    head(
      "Отдельные повторы",
      select(
        "labTrialSort",
        [
          ["seed", "По номеру"],
          ["best", "Сначала лучшие"],
          ["worst", "Сначала худшие"],
        ],
        labTrialSort,
      ),
    ) + `<div id="trialRows">${trialPage(data)}</div>`,
  )}
  </div>`;
}

function sampleTable(samples) {
  return table(
    ["Жеребьёвка", "Зачислено", "1-й выбор", "2-й выбор", "3-й выбор", "Без места"],
    samples.map((s) => [
      s.seed,
      num(s.count),
      num(s.first),
      num(s.second),
      num(s.third),
      num(s.lost),
    ]),
  );
}

function trialPage(data) {
  const items = [...data.trialsData];
  if (labTrialSort === "best") items.sort((a, b) => b.count - a.count);
  if (labTrialSort === "worst") items.sort((a, b) => a.count - b.count);
  const chunk = 20;
  const pages = Math.ceil(items.length / chunk);
  labTrialPage = Math.max(0, Math.min(pages - 1, labTrialPage));
  const start = chunk * labTrialPage;
  const navigation = `<div class="actions">
    ${labTrialPage ? square("lab-back", "chevron-left", "Назад") : ""}
    <span>Страница ${labTrialPage + 1} из ${pages}</span>
    ${labTrialPage + 1 < pages ? square("lab-next", "chevron-right", "Далее") : ""}</div>`;
  return navigation + sampleTable(items.slice(start, start + chunk));
}

function labCapacity(data) {
  const filterOptions = [
    ["changed", "С добавленными местами"],
    ["unmet", "Спрос без зачисления"],
    ["full", "Заполненные группы"],
    ["free", "Есть свободные места"],
    ["all", "Все группы"],
  ];
  if (!data.spent && labGroupFilter === "changed") labGroupFilter = "all";
  return `<div class="stack">
    ${panel(
      head("Резерв площадок", labDownload("groups", "Группы CSV")) +
        `<p>Из ${data.budget} дополнительных мест система использовала ${data.spent}. Каждое добавленное место позволило зачислить ещё одного студента. Учитывается вместимость зала, остальные ограничения сохранены.</p>
      <div class="tools">${select("labGroupFilter", filterOptions, labGroupFilter)}
       ${input("labSearch", "", "search", 'id="labSearch" placeholder="Код группы или курс"')}</div>
      <div id="capacityRows">${capacityRows(data, "")}</div>`,
    )}
    ${
      data.paths.length
        ? panel(
            head("Как освобождается место") +
              `<p>Выберите шаг планирования. Стрелка показывает временный перевод, благодаря которому освободилось место. После выбора всех лимитов система повторяет оптимизацию приоритетов.</p>` +
              select(
                "labPath",
                data.paths.map((path, i) => [i, "Шаг " + (i + 1) + " · " + path[0].to]),
              ) +
              `<div id="pathView">${pathView(data.paths[0])}</div>`,
          )
        : ""
    }
  </div>`;
}

function capacityRows(data, query) {
  const rows = data.groups.filter((g) => {
    if (!textSearch(g.code + " " + g.course, query)) return false;
    switch (labGroupFilter) {
      case "changed":
        return g.added > 0;
      case "unmet":
        return g.unmet > 0;
      case "full":
        return !g.free;
      case "free":
        return g.free > 0;
      default:
        return true;
    }
  });
  if (!rows.length) return empty("Нет групп по заданным условиям");
  return (
    table(
      [
        "Группа",
        "Курс",
        "Лимит",
        "Предел зала",
        "Спрос",
        "Без места¹",
        "Было",
        "Добавлено",
        "Стало",
      ],
      rows.map((g) => [
        h(g.code),
        h(g.course),
        g.limit,
        g.ceiling,
        g.demand,
        g.unmet,
        g.before,
        g.added ? badge("+" + g.added, "green") : "—",
        g.after,
      ]),
    ) +
    "<p>¹ Заявители, которые выбрали эту группу и остались без места до расширения. Один студент может быть учтён в нескольких строках.</p>"
  );
}

function pathView(steps) {
  return steps
    .map(
      (step, i) => `<div class="pair">
    <span>${i + 1}. ${step.from ? h(step.from) : "Студент без места"} → <b>${h(step.to)}</b></span>
    ${badge("Приоритет " + step.rank, "green")}</div>`,
    )
    .join("");
}

function labCohorts(data) {
  const segments = [
    ["faculty", "Факультеты"],
    ["year", "Курсы обучения"],
    ["access", "Условия допуска"],
    ["choices", "Число допустимых вариантов"],
  ];
  const cols = ["До расширения", "Без места", "1-й выбор", "2-й выбор", "3-й выбор"];
  return `<div class="stack">${panel(
    head("Охват по категориям", select("labSegment", segments, labSegment)) +
      `<div id="segmentView">${segmentView(data)}</div>`,
  )}
  ${panel(
    head("Изменения назначений") +
      `<p>Строки показывают приоритет до расширения, столбцы — после него. Диагональ означает сохранение номера приоритета.</p>` +
      table(
        cols,
        data.changes.map((row, i) => [
          cols[i + 1],
          ...row.map((n, j) => {
            const better = j !== 0 && (i === 0 || j < i);
            if (!n) return "—";
            return badge(num(n), i === j ? "gray" : better ? "green" : "amber");
          }),
        ]),
      ),
  )}</div>`;
}

function segmentView(data) {
  const rows = data.segments[labSegment];
  return (
    table(
      [
        "Категория",
        "Подано",
        "Допустимо",
        "Охват до",
        "Охват после",
        "Получили место",
        "Потеряли место",
        "1-й выбор²",
      ],
      rows.map((s) => [
        h(s.label),
        num(s.total),
        num(s.valid),
        studyPercent(s.before, s.total),
        studyPercent(s.after, s.total),
        num(s.gain),
        num(s.loss),
        studyPercent(s.first, s.valid),
      ]),
    ) +
    "<p>² Доля первых выборов после расширения среди заявок с допустимыми группами. Изменение общего охвата может сопровождаться перераспределением мест между категориями.</p>"
  );
}

function labProof(data) {
  function showBound(label, metrics) {
    const c = metrics.certificate;
    return panel(
      head(label, badge("Проверено", "green")) +
        `<div class="bound-formula">${num(c.outside)} + ${num(c.seats)} = ${num(c.bound)}</div>
      <div class="pair"><span>Вне найденного множества</span><b>${num(c.outside)}</b></div>
      <div class="pair"><span>Студенты в множестве</span><b>${num(c.reachable)}</b></div>
      <div class="pair"><span>Доступные им группы</span><b>${num(c.groups)}</b></div>
      <div class="pair"><span>В них мест</span><b>${num(c.seats)}</b></div>
      <div class="pair"><span>Минимум без места</span><b>${num(c.shortage)}</b></div>
      <div class="pair"><span>Фактически зачислено</span><b>${num(metrics.enrolled)}</b></div>`,
    );
  }
  return `<div class="stack">
    ${panel(
      head("Можно ли зачислить больше?") +
        `<p>Начинаем со всех студентов без места, добавляем все группы из их допустимых заявок и всех зачисленных в эти группы. Повторяем до тех пор, пока множество не перестанет расти.</p>
      <p>Получившиеся студенты могут занять только места в найденных группах. Даже если все остальные получат места, охват не превысит сумму ниже. Совпадение с фактическим результатом подтверждает максимум по числу зачисленных.</p>`,
    )}
    <div class="bounds">${showBound("Исходные лимиты", data.baseline)}${showBound("С резервом", data.scenario)}</div>
    ${panel(
      head("Фильтры допуска") +
        `<p>Заявок без доступных вариантов — ${num(data.baseline.certificate.empty)}.</p>` +
        (Object.entries(data.excluded)
          .map(([reason, n]) => `<div class="pair">${h(reason)}<b>${n}</b></div>`)
          .join("") || "Все варианты прошли проверку."),
    )}
  </div>`;
}

function configureStudy() {
  modal(
    "Новый эксперимент",
    `<p>Заявки и лимиты фиксируются на момент запуска. Списки зачисления и фактическая вместимость останутся прежними.</p>` +
      form(
        "studySetup",
        field(
          "Название",
          input("name", D.term + " · сравнение способов", "text", 'maxlength="100"'),
        ) +
          field(
            "Количество случайных очередей",
            input("trials", 100, "number", 'min="1" max="500"'),
          ) +
          field(
            "Первое число жеребьёвки",
            input("seed", D.seed, "number", 'min="0" max="1000000000"'),
          ) +
          field("Бюджет дополнительных мест", input("budget", 30, "number", 'min="0" max="200"')),
        "Провести эксперимент",
      ),
  );
}

async function launchStudy(params) {
  const launch = $("#studySetup .primary");
  launch.disabled = true;
  launch.textContent = "Рассчитываем варианты…";
  try {
    labState = await api("study-create", params);
    labTab = "summary";
    labGroupFilter = "changed";
    labTrialPage = 0;
    $("#dialog").close();
    await reload();
    $("main").innerHTML = renderResearch();
    window.scrollTo(0, 0);
    toast("Эксперимент сохранён");
  } finally {
    launch.disabled = false;
    launch.textContent = "Провести эксперимент";
  }
}

function researchClick(action, id) {
  switch (action) {
    case "lab-create":
      return configureStudy();
    case "lab-tab":
      labTab = id;
      $("main").innerHTML = renderResearch();
      window.scrollTo(0, 0);
      break;
    case "lab-bin": {
      const data = labState.report;
      const bin = data.histogram[+id];
      const samples = data.trialsData.filter((t) => bin.from <= t.count && t.count <= bin.to);
      modal(
        "Зачислено от " + bin.from + " до " + bin.to,
        samples.length ? sampleTable(samples) : empty("Нет наблюдений"),
        true,
      );
      break;
    }
    case "lab-back":
    case "lab-next":
      labTrialPage += action === "lab-back" ? -1 : 1;
      $("#trialRows").innerHTML = trialPage(labState.report);
      break;
  }
}

document.addEventListener("change", ({ target }) => {
  const value = target.value;
  switch (target.id) {
    case "labHistory":
      return guard(async () => {
        labState = await api("study-view", { id: value });
        labTrialPage = 0;
        $("main").innerHTML = renderResearch();
      });
    case "labTrialSort":
      labTrialSort = value;
      labTrialPage = 0;
      $("#trialRows").innerHTML = trialPage(labState.report);
      break;
    case "labSegment":
      labSegment = value;
      $("#segmentView").innerHTML = segmentView(labState.report);
      break;
    case "labGroupFilter":
      labGroupFilter = value;
      $("#capacityRows").innerHTML = capacityRows(labState.report, $("#labSearch").value);
      break;
    case "labPath":
      $("#pathView").innerHTML = pathView(labState.report.paths[+value]);
      break;
  }
});
document.addEventListener("input", ({ target }) => {
  if (target.id === "labSearch")
    $("#capacityRows").innerHTML = capacityRows(labState.report, target.value);
});
