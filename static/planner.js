"use strict";

const criterionNames = {
  sport: "Любимые направления",
  time: "Удобное время",
  level: "Уровень занятий",
  demand: "Низкий спрос",
};
const plannerModes = {
  preferred: ["Предпочитаю", "check"],
  excluded: ["Занят", "x"],
  neutral: ["Подходит", "minus"],
  fixed: ["Пара", "lock-keyhole"],
};
let planner;
let configuration;
let plannerTab = "results";
let compareIds = [];
let planCourse = "";
let planQuery = "";
let planSort = "score";
let planOffset = 0;

function plannerHeading() {
  return title(
    "Подбор групп",
    D.term + " · Укажите удобное время и сравните варианты перед подачей заявки.",
    button("nav", "Моя заявка · " + choices.length + "/3", "clipboard-list", "outline", "request"),
  );
}

async function plannerPage() {
  planner = await api("planner-load");
  configuration = structuredClone(planner.settings);
  compareIds = [...planner.suggested];
  planCourse = "";
  planQuery = "";
  planSort = "score";
  planOffset = 0;
  plannerTab =
    configuration.favorites.length ||
    configuration.preferred.length ||
    configuration.excluded.length ||
    configuration.level
      ? "results"
      : "settings";
  return renderPlanner();
}

function renderPlanner() {
  const tabs = [
    ["settings", "Мои условия"],
    ["results", "Подходят · " + planner.groups.length],
    ["compare", "Сравнить · " + compareIds.length],
  ];
  return (
    plannerHeading() +
    `<div class="lab-tabs">
    ${tabs.map(([k, label]) => button("plan-tab", label, "", plannerTab === k ? "current" : "", k)).join("")}
    </div>` +
    (plannerTab === "settings"
      ? plannerSettings()
      : plannerTab === "compare"
        ? comparePage()
        : resultsPage())
  );
}

function favoriteChoices() {
  return D.courses
    .map((course) => {
      const rank = configuration.favorites.indexOf(course.id);
      return button(
        "plan-favorite",
        h(course.title) + (rank >= 0 ? " · " + (rank + 1) : ""),
        course.icon,
        rank >= 0 ? "soft" : "outline",
        course.id,
      );
    })
    .join("");
}

function slotMode(id) {
  if (planner.fixed.includes(id)) return "fixed";
  if (configuration.excluded.includes(id)) return "excluded";
  if (configuration.preferred.includes(id)) return "preferred";
  return "neutral";
}

function timeGrid() {
  const headings = days
    .slice(0, 6)
    .map((day) => `<b>${day}</b>`)
    .join("");
  const grid = times
    .map((time, i) => {
      const row = days
        .slice(0, 6)
        .map((day, d) => {
          const id = d * 5 + i;
          const mode = slotMode(id);
          const [text, symbol] = plannerModes[mode];
          const name = day + " " + time + " · " + text;
          return `<button type="button" class="slot ${mode}" data-act="plan-slot"
        aria-label="${name}" title="${name}" data-id="${id}" ${mode === "fixed" ? "disabled" : ""}>
        ${icon(symbol, 16)}
        </button>`;
        })
        .join("");
      return `<b>${time}</b>${row}`;
    })
    .join("");
  return `<div class="availability"><span></span>${headings}${grid}</div>`;
}

function timeLegend() {
  return `<div class="availability-key">
    ${Object.entries(plannerModes)
      .map(
        ([key, [text, symbol]]) =>
          `<span><i class="slot ${key}">${icon(symbol, 13)}</i>${text}</span>`,
      )
      .join("")}
  </div>`;
}

function planWeights() {
  return Object.entries(criterionNames)
    .map(([key, label]) => {
      const value = configuration.weights[key];
      return `<label class="weight-line">
       <div class="between"><span>${label}</span><b id="weight-${key}">${value}</b></div>
       <input type="range" min="0" max="100" step="5" data-weight="${key}" value="${value}">
    </label>`;
    })
    .join("");
}

function plannerSettings() {
  const levels = Array.from(new Set(D.courses.map((c) => c.level))).sort();
  const sports = panel(
    head("1. Какие занятия вам нравятся?", badge("До пяти направлений")) +
      "<p>Нажимайте в порядке предпочтения. Повторный выбор убирает направление.</p>" +
      `<div class="sport-picker" id="favoriteList">${favoriteChoices()}</div>`,
  );
  const timetable = panel(
    head("2. Когда удобно заниматься?", button("plan-reset-slots", "Очистить", "", "link")) +
      "<p>Первое нажатие отмечает удобный час, второе исключает его, третье снимает ограничение. Обязательные пары заблокированы.</p>" +
      `<div id="availability">${timeGrid()}</div>` +
      timeLegend(),
  );
  const preferences = panel(
    head("3. Что важнее?") +
      field(
        "Уровень занятий",
        select("planLevel", [["", "Любой"], ...levels.map((v) => [v, v])], configuration.level),
      ) +
      `<p>Для каждого критерия задайте важность от 0 до 100. Вес неуказанных условий не учитывается.</p>
    ${planWeights()}
    <label class="check-line"><input type="checkbox" id="planDiverse" ${configuration.diverse ? "checked" : ""}>
      Разные виды спорта в тройке</label>`,
  );
  return `<div class="stack">${sports}
    <div class="bounds">${timetable}${preferences}</div>
    ${panel(`<div class="between plan-save">
        <span>Сохраняются настройки подбора. Подать заявку можно отдельно.</span>
        ${button("plan-save", "Сохранить и подобрать", "search")}
    </div>`)}</div>`;
}

function countExclusions() {
  const items = Object.entries(planner.excluded);
  if (!items.length) return "";
  return `<details class="exercise">
    <summary>Исключено групп · ${items.reduce((n, [k, v]) => n + v, 0)}</summary>
    ${items.map(([why, count]) => `<div class="pair"><span>${h(why)}</span><b>${count}</b></div>`).join("")}
    <p>Если действуют несколько ограничений, группа учитывается по первому из них.</p>
  </details>`;
}

function planScore(group) {
  if (group.score === null) return badge("Без оценки", "gray");
  const tone = group.score >= 75 ? "green" : group.score >= 45 ? "blue" : "gray";
  return badge(studyNumber(group.score) + " / 100", tone);
}

function planRows() {
  const list = planner.groups.filter((group) => {
    if (planCourse && group.course != planCourse) return false;
    return textSearch([group.code, group.title, group.teacher, group.room].join(" "), planQuery);
  });
  if (!list.length)
    return empty("Нет подходящих групп. Проверьте поисковый запрос и личную занятость.");
  if (planSort === "demand") list.sort((a, b) => a.interest - b.interest);
  if (planSort === "time") list.sort((a, b) => b.timeMatches - a.timeMatches);
  if (planSort === "title") list.sort((a, b) => a.title.localeCompare(b.title, "ru"));
  const limit = 15;
  const start = Math.min(planOffset, Math.floor((list.length - 1) / limit) * limit);
  const items = list.slice(start, start + limit);
  const rows = items.map((group) => {
    const chosen = compareIds.includes(group.id);
    return [
      button("plan-details", h(group.code), "", "link", group.id),
      h(group.title) + `<small>${h(group.teacher)}</small>`,
      group.times + `<small>${h(group.room)}</small>`,
      group.demand + " / " + group.capacity,
      planScore(group),
      button(
        "plan-compare",
        chosen ? "В сравнении" : "Сравнить",
        chosen ? "check" : "plus",
        chosen ? "soft" : "outline",
        group.id,
      ),
    ];
  });
  const control = `<div class="between">
    <span>${start + 1}–${start + items.length} из ${list.length}</span>
    <div class="row">${start ? square("plan-prev", "chevron-left", "Назад") : ""}
      ${start + limit < list.length ? square("plan-next", "chevron-right", "Далее") : ""}</div></div>`;
  return (
    control + table(["Группа", "Направление", "Расписание", "Спрос / мест", "Баллы", ""], rows)
  );
}

function comparisonControls() {
  return `<div class="actions">
    ${button("plan-tab", "Сравнить · " + compareIds.length + "/3", "layers", "primary", "compare")}
    ${button("plan-clear", "Очистить", "", "link")}
    ${button("plan-suggest", "Вернуть рекомендации", "", "link")}
  </div>`;
}

function suggestedGroups() {
  return `<div class="cards plan-suggestions">${planner.suggested
    .map((id, i) => {
      const g = planner.groups.find((row) => row.id === id);
      return panel(
        `<div class="between">${tile(g.icon, tones[i])}${planScore(g)}</div>
       <h3>${h(g.title)}</h3>
       <p>${h(g.code)} · ${h(g.teacher)}<br>${g.times}</p>
       ${button("plan-details", "Как рассчитано", "info", "link", g.id)}`,
      );
    })
    .join("")}</div>`;
}

function resultsPage() {
  const filters = `<div class="tools">
    ${input("planQuery", planQuery, "search", 'id="planQuery" placeholder="Курс, группа или преподаватель"')}
    ${select("planCourse", [["", "Все направления"], ...planner.courses.map((c) => [c.id, c.title + " · " + c.count])], planCourse)}
    ${select(
      "planSort",
      [
        ["score", "По баллам"],
        ["demand", "Меньше спрос"],
        ["time", "Удобное время"],
        ["title", "По алфавиту"],
      ],
      planSort,
    )}
    </div>`;
  return (
    suggestedGroups() +
    panel(
      head(
        "Подходящие группы",
        button("plan-tab", "Изменить условия", "sliders-horizontal", "link", "settings"),
      ) +
        `<p>Баллы описывают соответствие вашим условиям. Спрос показывает число первых выборов. Итог зачисления зависит от всех заявок.</p>` +
        countExclusions() +
        filters +
        `<div id="comparisonControls">${comparisonControls()}</div>
       <div id="plannedGroups">${planRows()}</div>`,
    )
  );
}

function scoreDetails(id) {
  const g = planner.groups.find((row) => row.id == id);
  const notes = {
    sport: g.favorite ? "Выбор № " + g.favorite : "Нет в избранном",
    time: g.timeMatches + " из " + g.slots.length + " пар",
    level: h(g.level),
    demand: g.demand + " на " + g.capacity + " мест",
  };
  const rows = Object.entries(g.parts).map(([k, part]) => [
    criterionNames[k],
    notes[k],
    part.used ? studyNumber(part.points) + " / " + studyNumber(part.maximum) : "Не учитывается",
  ]);
  const selected = compareIds.includes(g.id);
  modal(
    h(g.title) + " · " + h(g.code),
    `<p>${h(g.teacher)} · ${h(g.room)}<br>${g.times}</p>` +
      head("Состав оценки", planScore(g)) +
      table(["Критерий", "Значение", "Баллы"], rows) +
      `<p>Веса активных критериев приведены к 100 баллам. За направления по порядку начисляется 100, 80, 60, 40 или 20% веса. Время учитывается по доле совпавших пар, уровень — по точному совпадению.</p>
    <p>Баллы за низкий спрос равны весу, делённому на единицу плюс отношение первых выборов к вместимости. Это ориентир, а не вероятность зачисления.</p>` +
      button(
        "plan-compare",
        selected ? "Убрать из сравнения" : "В сравнение",
        selected ? "minus" : "plus",
        "outline",
        g.id,
      ) +
      (D.open
        ? button(
            "plan-add",
            choices.includes(g.id) ? "Уже в заявке" : "Добавить в черновик",
            "clipboard-list",
            "primary",
            g.id,
          )
        : ""),
    true,
  );
}

function comparePage() {
  const list = compareIds.map((id) => planner.groups.find((g) => g.id === id)).filter(Boolean);
  if (!list.length)
    return panel(
      empty("Выберите группы для сравнения") +
        button("plan-tab", "К вариантам", "arrow-left", "primary", "results"),
    );
  const fields = [
    ["Курс", (g) => h(g.title)],
    ["Преподаватель", (g) => h(g.teacher)],
    ["Время", (g) => g.times],
    ["Площадка", (g) => h(g.room)],
    ["Уровень", (g) => h(g.level)],
    ["Спрос / мест", (g) => g.demand + " / " + g.capacity],
    ["Оценка", (g) => planScore(g)],
    ["Обоснование", (g) => button("plan-details", "Подробнее", "info", "link", g.id)],
    ["", (g) => button("plan-compare", "Убрать", "x", "outline", g.id)],
  ];
  const rows = fields.map(([title, render]) => [title, ...list.map(render)]);
  const actions =
    button("plan-tab", "Другие группы", "arrow-left", "outline", "results") +
    (D.open ? button("plan-draft", "Перенести в черновик", "clipboard-list") : "");
  return panel(
    head("Сравнение групп") +
      table(["Параметр", ...list.map((g) => h(g.code))], rows) +
      "<p>При переносе порядок столбцов задаёт приоритеты. Вы сможете изменить их до отправки заявки.</p>" +
      `<div class="actions">${actions}</div>`,
  );
}

function switchSlot(id) {
  const previous = slotMode(id);
  if (previous === "fixed") return;
  configuration.preferred = configuration.preferred.filter((s) => s !== id);
  configuration.excluded = configuration.excluded.filter((s) => s !== id);
  if (previous === "neutral") configuration.preferred.push(id);
  if (previous === "preferred") configuration.excluded.push(id);
  $("#availability").innerHTML = timeGrid();
  $("#availability [data-id='" + id + "']").focus({ preventScroll: true });
}

function toggleFavorite(id) {
  const list = configuration.favorites;
  if (list.includes(id)) configuration.favorites = list.filter((g) => g !== id);
  else if (list.length < 5) list.push(id);
  else return toast("Выбрано пять направлений");
  $("#favoriteList").innerHTML = favoriteChoices();
}

function toggleComparison(id) {
  const position = compareIds.indexOf(id);
  if (position >= 0) compareIds.splice(position, 1);
  else if (compareIds.length === 3) return toast("Сначала уберите один из трёх вариантов");
  else compareIds.push(id);
  $("#dialog").close();
  $("main").innerHTML = renderPlanner();
}

async function savePlanner() {
  const payload = await api("planner-save", { settings: configuration });
  planner = payload;
  configuration = structuredClone(payload.settings);
  compareIds = [...planner.suggested];
  planOffset = 0;
  planQuery = planCourse = "";
  planSort = "score";
  plannerTab = "results";
  $("main").innerHTML = renderPlanner();
  window.scrollTo(0, 0);
  toast("Настройки сохранены");
}

function plannerClick(action, id) {
  switch (action) {
    case "plan-tab":
      if (
        plannerTab === "settings" &&
        id !== "settings" &&
        JSON.stringify(configuration) !== JSON.stringify(planner.settings)
      ) {
        return toast("Сохраните условия, чтобы обновить подбор");
      }
      plannerTab = id;
      $("main").innerHTML = renderPlanner();
      window.scrollTo(0, 0);
      break;
    case "plan-favorite":
      return toggleFavorite(+id);
    case "plan-slot":
      return switchSlot(+id);
    case "plan-reset-slots":
      configuration.preferred = [];
      configuration.excluded = [];
      $("#availability").innerHTML = timeGrid();
      break;
    case "plan-save":
      return savePlanner();
    case "plan-details":
      return scoreDetails(+id);
    case "plan-compare":
      return toggleComparison(+id);
    case "plan-clear":
    case "plan-suggest":
      compareIds = action === "plan-clear" ? [] : [...planner.suggested];
      $("main").innerHTML = renderPlanner();
      break;
    case "plan-prev":
    case "plan-next":
      planOffset = Math.max(0, planOffset + (action === "plan-next" ? 15 : -15));
      $("#plannedGroups").innerHTML = planRows();
      break;
    case "plan-add":
      if (!choices.includes(+id)) {
        if (choices.length === 3) return toast("В черновике уже три группы");
        choices.push(+id);
      }
      return navigate("request");
    case "plan-draft":
      if (choices.length)
        return ask(
          "Обновить черновик?",
          "Текущий выбор будет заменён. Отправленная ранее заявка изменится только после сохранения в разделе «Моя заявка».",
          "plan-replace",
          "Обновить черновик",
        );
      return useComparison();
    case "plan-replace":
      return useComparison();
  }
}

function useComparison() {
  choices = [...compareIds];
  return navigate("request");
}

document.addEventListener("input", ({ target }) => {
  const key = target.dataset.weight;
  if (key) {
    configuration.weights[key] = +target.value;
    $("#weight-" + key).textContent = target.value;
  }
  if (target.id === "planQuery") {
    planQuery = target.value;
    planOffset = 0;
    $("#plannedGroups").innerHTML = planRows();
  }
});
document.addEventListener("change", ({ target }) => {
  switch (target.id) {
    case "planLevel":
      configuration.level = target.value;
      break;
    case "planDiverse":
      configuration.diverse = target.checked;
      break;
    case "planCourse":
    case "planSort":
      if (target.id === "planCourse") planCourse = target.value;
      else planSort = target.value;
      planOffset = 0;
      $("#plannedGroups").innerHTML = planRows();
      break;
  }
});
