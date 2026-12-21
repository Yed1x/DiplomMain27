"use strict";
const $ = (s) => document.querySelector(s),
  $$ = (s) => Array.from(document.querySelectorAll(s));
const h = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const icon = (name, size = 19) =>
  `<svg width="${size}" height="${size}" class="i" aria-hidden="true"><use href="/static/icons.svg#${h(name)}"/></svg>`;
const num = (n) => (+n).toLocaleString("ru-RU"),
  pct = (a, b) => (b ? Math.round((a / b) * 100) : 0);
const date = (d, opts = { day: "numeric", month: "long" }) =>
  new Date(d + "T12:00:00").toLocaleDateString("ru-RU", opts);
const short = (d) => date(d, { day: "numeric", month: "short" }).replace(".", "");
const shift = (day, n) =>
  new Date(new Date(day + "T12:00:00Z").getTime() + n * 86400000).toISOString().slice(0, 10);
const dow = (d) => (new Date(d + "T12:00:00").getDay() + 6) % 7;
const days = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"],
  times = ["09:00", "10:40", "12:30", "14:10", "15:50"];
const roles = { student: "Студент", teacher: "Преподаватель", admin: "Администратор" };
const roleIcons = { student: "graduation-cap", teacher: "book-open", admin: "shield-check" };
const marks = {
  present: "Присутствие",
  late: "Опоздание",
  absent: "Пропуск",
  excused: "Уважительная",
};
const markTone = { present: "green", late: "amber", absent: "red", excused: "gray" };
const pages = {
  available: ["calendar-plus", "Доступные занятия"],
  planner: ["sliders-horizontal", "Подбор групп"],
  research: ["chart-spline", "Исследование"],
  monitor: ["chart-column", "Мониторинг"],
  tasks: ["list-checks", "Задания"],
  database: ["database", "База данных"],
  home: ["layout-dashboard", "Обзор"],
  catalog: ["book-open", "Каталог курсов"],
  request: ["clipboard-list", "Моя заявка"],
  calendar: ["calendar-days", "Расписание"],
  progress: ["chart-no-axes-combined", "Мой прогресс"],
  journal: ["notebook-tabs", "Журнал"],
  reports: ["file-chart-column", "Отчёты"],
  groups: ["users-round", "Учебные группы"],
  students: ["graduation-cap", "Студенты"],
  allocation: ["shuffle", "Распределение"],
  audit: ["history", "Журнал действий"],
  messages: ["bell", "Уведомления"],
};
const menu = {
  student: [
    "home",
    "available",
    "catalog",
    "planner",
    "request",
    "calendar",
    "progress",
    "tasks",
    "messages",
  ],
  teacher: ["home", "journal", "calendar", "monitor", "tasks", "reports", "messages"],
  admin: [
    "home",
    "groups",
    "students",
    "allocation",
    "research",
    "calendar",
    "monitor",
    "tasks",
    "reports",
    "database",
    "audit",
    "messages",
  ],
};
let D,
  role,
  page = "home",
  choices = [],
  week,
  groupId,
  lessonId,
  journal,
  subject,
  offset = 0,
  search = "",
  busy = false,
  timer,
  filter = "",
  calendarItems = [],
  studentQuery = "",
  scores = {},
  chosenStandard;
const button = (act, text, ic = "", style = "primary", id = "") =>
  `<button type="button" class="${style}" data-act="${act}" data-id="${h(id)}">${ic ? icon(ic, 17) : ""}${text}</button>`;
const square = (act, ic, title, id = "") =>
  `<button type="button" class="square" title="${title}" aria-label="${title}" data-act="${act}" data-id="${id}">${icon(ic)}</button>`;
const link = (to, title = "Все") =>
  button("nav", title + icon("chevron-right", 16), "", "link", to);
const badge = (s, c = "blue") => `<span class="badge ${c}">${s}</span>`;
const empty = (s) => `<div class="empty">${icon("inbox", 30)}${s}</div>`;
const head = (title, extra = "") => `<div class="between"><h2>${title}</h2>${extra}</div>`;
const panel = (s, cl = "") => `<section class="panel ${cl}">${s}</section>`;
const tile = (name, tone = "blue") => `<span class="tile ${tone}">${icon(name, 22)}</span>`;
const tones = ["blue", "purple", "cyan", "amber", "rose", "green"];
const options = (arr, sel) =>
  arr
    .map(
      ([k, v]) =>
        `<option value="${h(k)}" ${String(k) === String(sel) ? "selected" : ""}>${h(v)}</option>`,
    )
    .join("");
const field = (label, content) => `<label>${label}${content}</label>`;
const input = (name, value = "", type = "text", extra = "") =>
  `<input name="${name}" type="${type}" value="${h(value)}" required ${extra}>`;
const select = (name, arr, sel) =>
  `<select name="${name}" id="${name}">${options(arr, sel)}</select>`;
const table = (cols, rows) =>
  `<div class="scroll"><table><thead><tr>${cols.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
const stat = (title, n, ic, tone = "blue") =>
  panel(
    `<div class="row">${tile(ic, tone)}<span>${title}</span></div><strong>${n}</strong>`,
    "stat",
  );
const bar = (v) => `<div class="bar"><i style="width:${Math.min(v, 100)}%"></i></div>`;
const initials = (n) =>
  n
    .split(" ")
    .map((w) => w[0])
    .join("");
const groupSelect = (items, id, key = "groupSelect") =>
  select(
    key,
    items.map((g) => [g.id, g.code + " · " + g.title]),
    id,
  );
const findGroup = (id) => D.catalog.find((g) => g.id == id);
const upcoming = (ls) =>
  ls.filter((l) => !l.cancelled && (l.day > D.today || (l.day === D.today && l.until > D.time)));
const textSearch = (s, query) => s.toLowerCase().includes(query.trim().toLowerCase());
const searchBox = (ph) =>
  `<div class="search">${icon("search")}<input type="search" id="search" placeholder="${ph}" value="${h(search)}"></div>`;
const form = (action, body, text) =>
  `<form id="${action}">${body}<button class="primary">${text}</button></form>`;

function toast(text) {
  clearTimeout(timer);
  const el = $("#dialog[open] .warning") || $("#toast");
  el.textContent = text;
  el.classList.add("visible");
  timer = setTimeout(() => el.classList.remove("visible"), 4000);
}
function modal(title, html, wide = false) {
  const el = $("#dialog");
  el.className = wide ? "wide" : "";
  el.innerHTML =
    head(title, square("close", "x", "Закрыть")) + html + '<div class="warning"></div>';
  if (!el.open) el.showModal();
  el.scrollTop = 0;
}
async function api(action, data = {}) {
  const csrf = document.cookie
    .split("; ")
    .find((x) => x.startsWith("csrftoken="))
    ?.split("=")[1];
  const response = await fetch("/api/" + action, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
    body: JSON.stringify(data),
  });
  if (response.status === 401) {
    location.reload();
    throw Error("Сессия истекла. Войдите снова.");
  }
  const out = await response
    .json()
    .catch(() => ({ error: "Не удалось получить данные. Обновите страницу." }));
  if (!response.ok) throw Error(out.error);
  return out;
}
async function reload() {
  D = await api("state");
  role = D.me.role;
  choices = [...(D.choices || [])];
  if (!menu[role].includes(page)) page = "home";
  week ??= shift(D.today, -dow(D.today));
}
async function save(action, data, success, next = page) {
  await api(action, data);
  $("#dialog").close();
  await reload();
  await navigate(next);
  toast(success);
}
async function guard(fn) {
  if (busy) return;
  busy = true;
  document.body.classList.add("busy");
  try {
    await fn();
  } catch (err) {
    console.error(err);
    toast(err.message);
  } finally {
    busy = false;
    document.body.classList.remove("busy");
  }
}
function shell() {
  const unread = D.messages.filter((m) => !m.read).length;
  return `<aside>
   <div class="brand"><img src="/static/logo.svg" alt="">ТЕМП</div>
   <div class="school">Элективы по физкультуре<br><b>МУИВ</b></div>
   <nav>${menu[role].map((k) => button("nav", pages[k][1] + (k === "messages" && unread ? `<small>${unread}</small>` : ""), pages[k][0], page === k ? "active" : "", k)).join("")}</nav>
   <footer><span>${D.demo ? "Демо-режим" : h(D.me.number)}</span>${button("role", roles[role] + icon("chevrons-up-down", 16), roleIcons[role], "switch")}</footer>
  </aside><div class="backdrop" data-act="menu"></div>
  <div class="layout"><header><div class="row">${button("menu", "", "menu", "mobile")}<b>${page === "home" ? "Личный кабинет" : pages[page][1]}</b></div>
  <div class="row top-tools"><span class="semester">${icon("calendar-days", 17)}${D.current}</span>
   <div class="notify">${square("nav", "bell", "Уведомления", "messages")}${unread ? "<i></i>" : ""}</div>
   <button class="profile" data-act="role"><span class="avatar">${h(initials(D.me.name))}</span><div>${h(D.me.name)}<small>${roles[role]}${D.me.cohort ? " · " + D.me.cohort : ""}</small></div>${icon("chevron-down", 16)}</button></div></header>
   <main></main></div>`;
}
function title(main, sub = "", actions = "") {
  return `<div class="title between"><div><h1>${main}</h1>${sub ? `<p>${sub}</p>` : ""}</div>${actions}</div>`;
}
function lessonRows(ls) {
  return (
    ls
      .map(
        (l) => `<button class="lesson item" data-act="detail" data-id="${l.id}">
   <div class="date"><b>${l.day.slice(8)}</b><span>${date(l.day, { month: "short" }).replace(".", "")}</span></div>
   <div class="grow"><b>${h(l.title)}${role === "student" ? "" : " · " + h(l.code)}</b><small>${icon("map-pin", 15)}${h(l.venue)}</small></div>
   <div class="right"><b>${l.time} – ${l.until}</b><small>${l.cancelled ? badge("Отменено", "red") : l.day === D.today ? "Сегодня" : l.day === shift(D.today, 1) ? "Завтра" : days[dow(l.day)]}</small></div>
   ${icon("chevron-right", 17)}</button>`,
      )
      .join("") || empty("Занятий нет")
  );
}
function noticeRows(ls) {
  return (
    ls
      .map(
        (m) => `<button class="notice item" data-act="notice" data-id="${m.id}">
  ${m.sender !== "Кафедра" ? tile("message-circle", "purple") : m.title.includes("результат") || m.title.includes("Результат") ? tile("trophy", "amber") : tile("megaphone", "green")}
  <div class="grow"><b>${h(m.title)}</b><small>${h(m.sender)} · ${m.created}</small></div>${m.read ? "" : "<i></i>"}</button>`,
      )
      .join("") || empty("Пока нет уведомлений")
  );
}
function attendance() {
  const values = Object.values(D.marks),
    done = values.filter((m) => ["present", "late"].includes(m)).length;
  const n = values.length;
  return { done, n, miss: n - done, rate: pct(done, n) };
}
function overview() {
  if (!D.mine.length) return welcomeStudent();
  const { done, n, miss, rate } = attendance();
  const g = findGroup(D.enrolled);
  const msg = D.published
    ? g
      ? "Вы зачислены"
      : "Итоги набора"
    : D.choices.length
      ? "Заявка принята"
      : D.open
        ? "Запись на элективы"
        : "Запись завершена";
  return (
    title(
      "Привет, " + h(D.me.name.split(" ")[0]) + "!",
      date(D.today, { weekday: "long", day: "numeric", month: "long", year: "numeric" }),
    ) +
    `<div class="dashboard"><section class="hero"><div class="hero-content">
    <span class="pill"><i></i>${D.open ? "Набор открыт" : D.published ? "Распределение завершено" : "Идёт распределение"}</span>
    <h2>${msg}</h2><p>${D.term}${g ? " · " + h(g.code) : D.open ? " · до " + date(D.deadline) : ""}</p>
    ${button("nav", (D.choices.length || !D.open ? "Моя заявка" : "Выбрать курсы") + icon("arrow-right", 18), "", "white", D.choices.length || !D.open ? "request" : "catalog")}</div></section>
    ${panel(
      head("Посещаемость", square("nav", "arrow-up-right", "Мой прогресс", "progress")) +
        `<div class="ring-row"><div class="ring" style="--pct:${rate}%"><b>${rate}%</b></div>
    <div class="legend"><span><i></i>Посещено <b>${done}</b></span><span><i></i>Пропущено <b>${miss}</b></span></div></div>
    <div class="hours">${icon("clock-3", 17)}<b>${done * 2} из 64</b> акад. часов</div>`,
      "attendance",
    )}
    ${panel(head("Ближайшие занятия", link("calendar", "Расписание")) + lessonRows(upcoming(D.lessons).slice(0, 4)), "agenda")}
    ${panel(head("Уведомления", link("messages")) + noticeRows(D.messages.slice(0, 4)), "notices")}</div>`
  );
}
function staffHome() {
  const admin = role === "admin",
    size = D.groups.reduce((n, g) => n + g.size, 0);
  return (
    title(
      "Обзор кафедры",
      admin ? "Элективные курсы по физической культуре · МУИВ" : h(D.me.name) + " · " + D.current,
      admin
        ? button("nav", "Распределение", "shuffle", "primary", "allocation")
        : button("nav", "Открыть журнал", "notebook-tabs", "primary", "journal"),
    ) +
    `<div class="stats">${
      stat("Студенты", num(admin ? D.total : size), "graduation-cap") +
      stat("Группы", D.groups.length, "users", "purple") +
      (admin
        ? stat("Подано заявок", num(D.applications), "clipboard-check", "green") +
          stat("Отметки", num(D.attendance), "check-check", "amber")
        : stat("Занятий впереди", upcoming(D.lessons).length, "calendar-days", "green") +
          stat("Посещаемость", average() + "%", "chart-column", "amber"))
    }</div>` +
    (admin
      ? `<div class="dashboard">${panel(
          head("Спрос по первому выбору", badge(D.term)) +
            D.courses
              .map((c) => {
                const groups = D.catalog.filter((g) => g.course === c.id),
                  demand = groups.reduce((n, g) => n + g.demand, 0),
                  cap = groups.reduce((n, g) => n + (g.opened ? g.capacity : 0), 0);
                return `<div class="metric"><div class="between"><b>${h(c.title)}</b><span>${demand} / ${cap} мест</span></div>${bar(pct(demand, cap))}</div>`;
              })
              .join(""),
        )}
  <div class="stack">${panel(head("Набор · " + D.term) + `<h3>${num(D.applications)} из ${num(D.total)} студентов</h3>${bar(pct(D.applications, D.total))}<p>${D.published ? "Списки опубликованы" : "Приём заявок до " + date(D.deadline)}</p>` + link("allocation", "К распределению"))}
  ${panel(
    head("Учебная база", icon("database")) +
      [
        ["Преподаватели", D.teachers],
        ["Академические группы", D.cohorts.length],
        ["Площадки", D.rooms.length],
        ["Направления", D.courses.length],
        ["Результаты", num(D.results)],
      ]
        .map(([a, b]) => `<div class="pair"><span>${a}</span><b>${b}</b></div>`)
        .join("") +
      link("reports", "Открыть отчёты"),
  )}</div></div>`
      : `<div class="dashboard">${panel(head("Ближайшие занятия", link("calendar", "Расписание")) + lessonRows(upcoming(D.lessons).slice(0, 5)))}
  ${panel(head("Мои группы") + D.groups.map((g) => `<button class="item" data-act="teach" data-id="${g.id}">${tile(g.icon)}<div class="grow"><b>${h(g.code)} · ${g.size} чел.</b><small>${g.times}</small></div>${icon("chevron-right")}</button>`).join(""))}</div>`)
  );
}
function catalog() {
  return (
    title(
      "Каталог курсов",
      D.term + " · Выберите до трёх групп и укажите приоритеты.",
      button(
        "nav",
        "Моя заявка · " + choices.length + "/3",
        "clipboard-list",
        "primary",
        "request",
      ),
    ) +
    `<div class="tools">${searchBox("Найти курс или преподавателя")}${select(
      "filter",
      [
        ["", "Все направления"],
        ["adapt", "Адаптивные"],
        ["free", "Подходят по расписанию"],
      ],
      filter,
    )}</div><div class="cards" id="list"></div>`
  );
}
function courseList() {
  return (
    D.courses
      .map((c, i) => {
        const groups = D.catalog.filter((g) => g.course === c.id);
        const valid = groups.filter((g) => !g.reason);
        if (
          !groups.length ||
          (filter === "adapt" && !c.adaptive) ||
          (filter === "free" && !valid.length) ||
          !textSearch(c.title + " " + groups.map((g) => g.teacher + " " + g.code).join(" "), search)
        )
          return "";
        const chosen = groups.filter((g) => choices.includes(g.id)).length;
        return panel(
          `<div class="between">${tile(c.icon, tones[i % 6])}${chosen ? badge("В заявке · " + chosen, "green") : badge(h(c.level), "gray")}</div>
    <h3>${h(c.title)}</h3><p>${h(c.description)}</p><div class="between"><span>${valid.length} из ${groups.length} подходят</span>${button("course", "Группы " + icon("arrow-right", 16), "", "link", c.id)}</div>`,
          "course",
        );
      })
      .join("") || empty("По вашему запросу ничего не найдено")
  );
}
function pickCourse(id) {
  subject = +id;
  const c = D.courses.find((x) => x.id === subject);
  const groups = D.catalog
    .filter((g) => g.course === subject)
    .sort((a, b) => Number(!!a.reason) - Number(!!b.reason));
  modal(
    h(c.title),
    `<p>${h(c.description)}</p><p>До распределения показаны заявки по первому выбору и лимит группы. Окончательный список появится после публикации.</p>
  <div class="picktop between"><b>Выбрано ${choices.length} из 3</b>${button("nav", "К заявке", "arrow-right", "primary", "request")}</div>
  ${groups
    .map(
      (
        g,
      ) => `<div class="pick item"><div class="grow"><b>${h(g.code)} · ${g.times}</b><small>${h(g.teacher)} · ${h(g.room)}</small><small>${D.published ? "Свободно " + (g.capacity - g.size) + " из " + g.capacity : "Первый выбор у " + g.demand + " · Мест " + g.capacity}</small></div>
  ${!D.open ? badge("Набор завершён", "gray") : g.reason ? badge(g.reason, "gray") : choices.includes(g.id) ? button("choose", "Выбрано · " + (choices.indexOf(g.id) + 1), "check", "soft", g.id) : button("choose", "Выбрать", "plus", "outline", g.id)}</div>`,
    )
    .join("")}`,
    true,
  );
}
function requestPage() {
  const g = findGroup(D.enrolled);
  return (
    title(
      "Моя заявка",
      D.term + " · " + (D.open ? "Приём до " + date(D.deadline) : "Набор закрыт"),
      D.open ? button("nav", "Добавить группу", "plus", "outline", "catalog") : "",
    ) +
    `<div class="dashboard"><div class="stack">${
      D.published
        ? panel(
            head(g ? "Вы зачислены" : "Место не назначено") +
              (g
                ? `<h3>${h(g.title)} · ${h(g.code)}</h3><p>${h(g.teacher)} · ${h(g.room)}<br>${g.times}</p>` +
                  link("calendar", "Расписание")
                : "<p>Свяжитесь с кафедрой для подбора свободной группы.</p>"),
          )
        : ""
    }
  ${panel(
    head(
      "Приоритеты",
      badge(
        !D.open
          ? "Приём завершён"
          : choices.join() !== D.choices.join()
            ? "Не сохранено"
            : D.choices.length
              ? "Подано"
              : "Черновик",
        D.choices.length ? "green" : "blue",
      ),
    ) +
      (choices
        .map((id, i) => {
          const g = findGroup(id);
          return `<div class="item preference"><b class="rank">${i + 1}</b><div class="grow"><b>${h(g.title)} · ${h(g.code)}</b>
  <small>${h(g.teacher)} · ${h(g.room)}</small><small>${g.times}</small>${g.reason ? badge(g.reason, "red") : ""}</div>
  ${D.open ? `<div class="row">${i ? square("up", "arrow-up", "Повысить", i) : ""}${i < choices.length - 1 ? square("down", "arrow-down", "Понизить", i) : ""}${square("remove", "x", "Убрать", i)}</div>` : ""}</div>`;
        })
        .join("") || empty("Группы ещё не выбраны")) +
      (D.open
        ? `<div class="actions">${choices.length ? button("apply", D.choices.length ? "Сохранить заявку" : "Подать заявку", "check") : link("catalog", "Перейти в каталог")}${D.choices.length ? button("withdraw", "Отозвать", "", "danger") : ""}</div>`
        : ""),
  )}
  </div>${panel(head("Как проходит отбор") + `<p>Укажите группы в порядке предпочтения. Вы получите одно место. Можно менять выбор до окончания приёма.</p><p>Сначала система ищет места для максимального числа студентов, затем учитывает первые, вторые и третьи приоритеты.</p><p>При равенстве действует жеребьёвка с фиксированным числом ${D.seed}. Время подачи не влияет на результат.</p>`)}</div>`
  );
}
function progress() {
  const { done, n, miss, rate } = attendance();
  return (
    title("Мой прогресс", D.current + " · " + h(D.mine[0]?.title)) +
    `<div class="stats">${stat("Посещаемость", rate + "%", "chart-pie") + stat("Посещено", done + " / " + n, "calendar-check-2", "green") + stat("Пропуски", miss, "calendar-days", "amber") + stat("Акад. часы", done * 2 + " / 64", "clock", "purple")}</div>
   <div class="cards">${D.standards
     .map((st) => {
       const rows = D.results.filter((r) => r.standard_id === st.id),
         last = rows.at(-1)?.value;
       return panel(
         head(
           h(st.name),
           last
             ? badge(
                 (st.higher ? last >= st.target : last <= st.target) ? "Выполнено" : "В процессе",
                 "blue",
               )
             : "",
         ) +
           `<p>Учебная цель · ${st.higher ? "от" : "до"} ${st.target} ${st.unit}</p>` +
           (rows.length
             ? rows
                 .map(
                   (r) =>
                     `<div class="result"><span>${short(r.lesson__day)}</span>${bar(pct(r.value, Math.max(st.target, ...rows.map((v) => v.value))))}<b>${r.value} ${st.unit}</b></div>`,
                 )
                 .join("")
             : empty("Пока нет результатов")),
       );
     })
     .join("")}</div>` +
    panel(
      head("История посещений", button("print", "Печать", "printer", "outline")) +
        table(
          ["Дата", "Занятие", "Тема", "Статус"],
          D.lessons
            .filter((l) => D.marks[l.id])
            .reverse()
            .map((l) => [
              date(l.day),
              h(l.title),
              h(l.topic),
              badge(marks[D.marks[l.id]], markTone[D.marks[l.id]]),
            ]),
        ),
    )
  );
}
async function calendar() {
  if (role === "admin") calendarItems = (await api("schedule", { group: groupId })).lessons;
  else calendarItems = D.lessons;
  const ls = calendarItems.filter((l) => l.day >= week && l.day < shift(week, 7));
  return (
    title(
      "Расписание",
      "Время московское · длительность пары 90 минут",
      role === "admin"
        ? groupSelect(D.groups, groupId)
        : '<a class="outline" href="/schedule.ics" title="Скачать текущее расписание для импорта в календарь">' +
            icon("download", 16) +
            "Календарь ICS</a>",
    ) +
    panel(
      `<div class="between tools"><h2>${short(week)} — ${date(shift(week, 6), { day: "numeric", month: "long", year: "numeric" })}</h2><div class="row">${square("prev", "chevron-left", "Прошлая неделя") + button("today", "Сегодня", "", "outline") + square("next", "chevron-right", "Следующая неделя")}</div></div>
  <div class="week">${days
    .map((d, i) => {
      const day = shift(week, i);
      return `<button data-act="day" data-id="${day}" class="${D.today === day ? "now" : ""}"><span>${d}</span><b>${day.slice(8)}</b>${ls.some((l) => l.day === day && !l.cancelled) ? "<i></i>" : ""}</button>`;
    })
    .join("")}</div>` +
        lessonRows(ls) +
        button("nearest", "Следующее занятие", "calendar-clock", "soft"),
    )
  );
}
function lessonModal(id) {
  const l = (page === "calendar" ? calendarItems : D.lessons).find((l) => l.id == id);
  const controls = role !== "student" && l.day >= D.today;
  modal(
    h(l.title) + " · " + h(l.code),
    `<p>${date(l.day)} · ${l.time} – ${l.until} ${l.cancelled ? badge("Отменено", "red") : ""}</p>
  <div class="pair">${icon("map-pin")}${h(l.venue)}</div><div class="pair">${icon("user-round")}${h(l.teacher)}</div>
  <p>${h(l.topic)}</p>` +
      (role === "teacher"
        ? button("openJournal", "Открыть журнал", "notebook-tabs", "soft", l.id)
        : "") +
      (role === "student"
        ? button("compose", "Написать преподавателю", "send", "soft", l.group)
        : "") +
      (controls
        ? form(
            "editLesson",
            input("id", id, "hidden") +
              field("Тема", input("topic", l.topic)) +
              field("Дата", input("day", l.day, "date", 'min="' + D.today + '"')) +
              field(
                "Начало",
                select(
                  "pair",
                  times.map((t, i) => [i, t]),
                  l.pair,
                ),
              ) +
              (role === "admin"
                ? field(
                    "Площадка",
                    select(
                      "room",
                      D.rooms.map((r) => [r.id, r.name]),
                      D.groups.find((g) => g.id === l.group).roomId,
                    ),
                  )
                : ""),
            l.cancelled ? "Восстановить занятие" : "Сохранить и уведомить",
          ) + (!l.cancelled ? button("cancelAsk", "Отменить занятие", "", "danger", l.id) : "")
        : ""),
  );
}
function notifications() {
  return (
    title(
      "Уведомления",
      "Сообщения и изменения расписания",
      button("read", "Прочитать все", "check-check", "outline"),
    ) + panel(noticeRows(D.messages))
  );
}
function compose(id) {
  modal(
    role === "student" ? "Сообщение преподавателю" : "Сообщение группе",
    form(
      "send",
      input("group", id, "hidden") +
        field("Текст", '<textarea name="body" required maxlength="1000"></textarea>'),
      "Отправить",
    ),
  );
}
function openNotice(id) {
  const m = D.messages.find((v) => v.id == id);
  modal(
    h(m.title),
    `<p>${h(m.sender)} · ${m.created}</p><div class="body">${h(m.body)}</div>` +
      (role === "student" && m.sender !== "Кафедра" && D.mine.length
        ? button("compose", "Написать преподавателю", "send", "outline", D.mine[0].id)
        : "") +
      (!m.read ? button("readOne", "Прочитано", "check", "soft", m.id) : ""),
  );
}
async function journalPage() {
  const ls = D.lessons.filter((l) => l.group == groupId);
  lessonId = lessonId || ls.filter((l) => l.day <= D.today).at(-1)?.id || ls[0].id;
  journal = await api("journal", { id: lessonId });
  scores = {};
  chosenStandard = D.standards[0].id;
  journal.scores.forEach((r) => ((scores[r.standard_id] ??= {})[r.student_id] = r.value));
  const titleText = journal.editable
    ? "Отметьте присутствие и внесите результаты."
    : "Просмотр состава. Редактирование доступно с даты проведения занятия.";
  return (
    title(
      "Электронный журнал",
      titleText,
      button("compose", "Сообщение группе", "send", "outline", groupId),
    ) +
    panel(
      `<div class="tools">${
        field("Группа", groupSelect(D.groups, groupId)) +
        field(
          "Занятие",
          select(
            "lessonSelect",
            ls.map((l) => [
              l.id,
              date(l.day) + " · " + l.time + (l.cancelled ? " · Отменено" : ""),
            ]),
            lessonId,
          ),
        ) +
        field(
          "Упражнение",
          select(
            "standard",
            D.standards.map((s) => [s.id, s.name + " · " + s.unit]),
            chosenStandard,
          ),
        )
      }</div>
   <div class="between"><b>${journal.roster.length} студентов</b>${journal.editable ? button("all", "Все присутствуют", "check-check", "soft") : ""}</div>` +
        table(
          ["Студент", "Группа", "Отметка", "Результат"],
          journal.roster.map((s) => [
            `<b>${h(s.name)}</b><small>${s.number}</small>`,
            s.cohort,
            `<select class="mark" data-student="${s.id}" ${journal.editable ? "" : "disabled"}>${options([["", "Без отметки"], ...Object.entries(marks)], journal.marks[s.id])}</select>`,
            `<input class="score" data-student="${s.id}" type="number" min="0.01" step="any" placeholder="—" value="${scores[chosenStandard]?.[s.id] ?? ""}" ${journal.editable ? "" : "disabled"}>`,
          ]),
        ) +
        (journal.editable
          ? ' <div class="sticky">' + button("record", "Сохранить журнал", "save") + "</div>"
          : ""),
    )
  );
}
function average() {
  return pct(
    D.groups.reduce((n, g) => n + g.present, 0),
    D.groups.reduce((n, g) => n + g.total, 0),
  );
}
function reports() {
  const dl = (url, text) =>
    `<a class="outline" href="/export/${url}">${icon("download", 16)}${text}</a>`;
  return (
    title(
      "Отчёты",
      D.current + " · Средняя посещаемость " + average() + "%",
      button("print", "Печать / PDF", "printer", "primary"),
    ) +
    panel(
      `<div class="tools">${dl("report", "Сводка CSV") + dl("attendance", "Посещения CSV") + dl("results", "Результаты CSV")}</div>` +
        searchBox("Поиск по группе, курсу, преподавателю") +
        '<div id="list"></div>',
    )
  );
}
function reportList() {
  return table(
    ["Группа", "Курс", "Преподаватель", "Состав", "Посещаемость", ""],
    D.groups
      .filter((g) => textSearch(g.code + g.title + g.teacher, search))
      .map((g) => [
        h(g.code),
        h(g.title),
        h(g.teacher),
        g.size + " / " + g.capacity,
        badge(pct(g.present, g.total) + "%", "green"),
        square("compose", "send", "Сообщение группе", g.id),
      ]),
  );
}
function groupsPage() {
  return (
    title(
      "Учебные группы",
      D.term + " · " + D.catalog.length + " групп",
      D.published ? "" : button("addGroup", "Новая группа", "plus"),
    ) +
    panel(`<div class="tools">${searchBox("Курс, код или преподаватель") + select("courseFilter", [["", "Все курсы"], ...D.courses.map((c) => [c.id, c.title])], filter)}
   ${D.published ? "" : button("editCourse", filter ? "Изменить курс" : "Новый курс", "book-open", "outline")}</div><div id="list"></div>`)
  );
}
function groupList() {
  return table(
    ["Группа", "Направление", "Преподаватель", "Расписание", "1-й выбор", "Мест", "Набор", ""],
    D.catalog
      .filter(
        (g) => (!filter || g.course == filter) && textSearch(g.code + g.title + g.teacher, search),
      )
      .map((g) => [
        h(g.code),
        h(g.title),
        h(g.teacher),
        g.times,
        g.demand,
        g.capacity,
        D.published
          ? badge(g.size + " зачислено")
          : g.opened
            ? badge("Открыт", "green")
            : badge("Закрыт", "gray"),
        D.published ? "" : square("editGroup", "pencil", "Изменить лимит", g.id),
      ]),
  );
}
function editCourse() {
  const c = D.courses.find((x) => x.id == filter) || {};
  modal(
    c.id ? "Карточка курса" : "Новый курс",
    form(
      "courseForm",
      input("id", c.id || "", "hidden") +
        field("Название", input("title", c.title)) +
        field(
          "Описание",
          `<textarea name="description" required maxlength="700">${h(c.description)}</textarea>`,
        ) +
        field("Уровень", input("level", c.level || "Базовый")) +
        field(
          "Допуск",
          select(
            "adaptive",
            [
              [0, "Общий"],
              [1, "Адаптированный"],
            ],
            Number(!!c.adaptive),
          ),
        ),
      "Сохранить",
    ),
  );
}
function editGroup(id) {
  const g = findGroup(id);
  modal(
    g ? h(g.title) + " · " + h(g.code) : "Новая группа",
    form(
      "groupForm",
      g
        ? input("id", id, "hidden") +
            field(
              "Набор",
              select(
                "opened",
                [
                  [1, "Открыт"],
                  [0, "Закрыт"],
                ],
                +g.opened,
              ),
            )
        : field(
            "Уникальный код",
            input("code", "", "text", 'maxlength="24" placeholder="Например, ЛА-21"'),
          ) +
            field(
              "Курс",
              select(
                "course",
                D.courses.map((c) => [c.id, c.title]),
                filter,
              ),
            ) +
            field(
              "Преподаватель",
              select(
                "teacher",
                D.coaches.map((c) => [c.id, c.name + " · " + c.number]),
              ),
            ) +
            field(
              "Зал",
              select(
                "room",
                D.rooms.map((c) => [c.id, c.name + " · " + c.capacity + " мест"]),
              ),
            ) +
            field(
              "Дни и время",
              select(
                "slot",
                Array.from({ length: 15 }, (_, i) => [
                  i,
                  days[Math.floor(i / 5)] +
                    " / " +
                    days[3 + Math.floor(i / 5)] +
                    " · " +
                    times[i % 5],
                ]),
              ),
            ),
      "Сохранить",
    ).replace(
      '<button class="primary">',
      field("Вместимость", input("capacity", g?.capacity || 30, "number", 'min="1" max="36"')) +
        '<button class="primary">',
    ),
  );
}
function activationCell(student) {
  if (student.activation === "active") return badge("Активен", "green");
  if (student.activation === "incomplete") return badge("Нет группы", "gray");
  const issued = student.activation === "issued";
  return `<div class="row">${button("roster-confirm", issued ? "Перевыпустить" : student.activation === "expired" ? "Код истёк" : "Выдать код", "", "link", student.id)}
    ${issued ? square("roster-cancel", "x", "Отозвать код", student.id) : ""}</div>`;
}

async function rosterClick(action, id, el) {
  if (action === "roster-copy") {
    const field = $("#issuedCode");
    field.select();
    try {
      await navigator.clipboard.writeText(field.value);
      el.textContent = "Скопировано";
    } catch {
      toast("Выделенный код можно скопировать вручную");
    }
    return;
  }
  if (action === "roster-confirm" || action === "roster-cancel") {
    const row = el.closest("tr").cells;
    const person = h([row[1], row[0], row[3]].map((cell) => cell.textContent).join(" · "));
    if (action === "roster-cancel")
      return ask(
        "Отозвать код?",
        person + "<br>Студенту потребуется новый код.",
        "roster-revoke",
        "Отозвать",
        id,
      );
    return ask(
      "Выдать код активации?",
      person + "<br>Сверьте личность студента. Предыдущий код сразу перестанет действовать.",
      "roster-issue",
      "Выдать код",
      id,
    );
  }
  if (action === "roster-revoke") {
    await api("revoke-code", { id });
    await navigate("students", false);
    return toast("Код отозван");
  }
  if (action === "roster-issue") {
    const result = await api("issue-code", { id });
    const expires = new Date(result.expires).toLocaleString("ru-RU", {
      dateStyle: "short",
      timeStyle: "short",
    });
    modal(
      "Код активации",
      `<p>${h(result.name)} · ${h(result.number)} · ${h(result.cohort)}</p>
      <label>Действует до ${h(expires)}<input id="issuedCode" readonly autocomplete="off" value="${h(result.code)}"></label>
      <p>Передайте код лично студенту. После закрытия окна посмотреть его снова нельзя.</p>
      <div class="actions">${button("roster-copy", "Скопировать")}${button("close", "Готово", "", "outline")}</div>`,
    );
    const secret = $("#issuedCode");
    $("#dialog").addEventListener(
      "close",
      () => {
        secret.remove();
        if (page === "students") guard(() => navigate("students", false));
      },
      { once: true },
    );
  }
}

async function students() {
  const r = await api("students", { query: studentQuery, offset });
  return (
    title(
      "Студенты",
      num(D.total) + " студентов · " + D.cohorts.length + " академических групп",
      button("import", "Импорт CSV", "plus"),
    ) +
    panel(
      `<form id="lookup" class="tools"><input type="search" name="query" placeholder="Фамилия, группа или номер билета" value="${h(studentQuery)}"><button class="primary">Найти</button></form>
   <div class="between"><b>Найдено ${num(r.count)}</b><div class="row">${offset ? square("prevPage", "chevron-left", "Назад") : ""}${Math.floor(offset / 40) + 1} / ${Math.max(1, Math.ceil(r.count / 40))}${offset + 40 < r.count ? square("nextPage", "chevron-right", "Далее") : ""}</div></div>` +
        table(
          [
            "Билет",
            "Студент",
            "Аккаунт",
            "Учебная группа",
            D.current,
            "Допуск",
            "Заявка",
            D.term,
            "",
          ],
          r.items.map((s) => [
            h(s.number),
            h(s.name),
            activationCell(s),
            h(s.cohort),
            h(s.active || "—"),
            s.adapted ? "Адаптивный" : "Общий",
            s.applied ? badge("Подана", "green") : "—",
            h(s.group || "—"),
            D.published ? square("transfer", "arrow-left-right", "Перевести", s.number) : "",
          ]),
        ),
    )
  );
}
async function transfer(number) {
  if (!number)
    return modal(
      "Корректировка зачисления",
      form("lookupTransfer", field("Номер билета", input("number")), "Подобрать группы"),
    );
  const r = await api("eligible", { number });
  const info = "<p>" + h(r.name) + " · " + h(number) + " · " + h(r.current) + "</p>";
  if (!r.options.length)
    return modal("Корректировка зачисления", info + empty("Нет подходящих свободных групп"));
  modal(
    "Корректировка зачисления",
    info +
      form(
        "transferForm",
        input("number", number, "hidden") +
          field(
            "Допустимые группы со свободными местами",
            select(
              "group",
              r.options.map((g) => [g.id, g.code + " · " + g.title + " · " + g.times]),
            ),
          ) +
          field("Основание", input("reason")),
        "Сохранить и уведомить",
      ),
  );
}
function comparison(s) {
  if (!s || s.baseline === undefined) return "";
  return panel(
    head(
      "Сравнение способов записи",
      badge("+" + num(s.enrolled - s.baseline) + " мест", "green"),
    ) +
      table(
        ["Способ", "Зачислено", "1-й выбор", "Без места"],
        [
          ["По очереди", num(s.baseline), num(s.baseline_first), num(s.total - s.baseline)],
          ["Совместно", num(s.enrolled), num(s.ranks[0]), num(s.total - s.enrolled)],
        ],
      ) +
      "<p>Для сравнения взят один порядок из той же жеребьёвки. При последовательной записи каждый занимает первое свободное место по своим приоритетам.</p>",
  );
}
function allocation() {
  const r = D.run,
    s = r?.stats;
  return (
    title(
      "Распределение",
      D.term + " · Жеребьёвка № " + D.seed,
      button("example", "Пример из статьи", "shuffle", "outline"),
    ) +
    `<div class="stats">${
      stat("Заявки", num(D.applications), "clipboard-check") +
      stat(
        "Открытые места",
        num(D.catalog.reduce((n, g) => n + (g.opened ? g.capacity : 0), 0)),
        "users",
        "purple",
      ) +
      stat("Назначено", s ? num(s.enrolled) : "—", "circle-check", "green") +
      stat("Без места", s ? num(s.total - s.enrolled) : "—", "clock", "amber")
    }</div>
   <div class="dashboard">${panel(
     head(
       "Результаты расчёта",
       badge(
         D.published ? "Опубликовано" : r ? "Предварительно" : "Сбор заявок",
         D.published ? "green" : "blue",
       ),
     ) +
       (s
         ? `<p>Расчёт № ${r.id} · ${num(s.total)} заявок · ${num(s.valid)} с допустимыми группами</p>` +
           s.ranks
             .map(
               (v, i) =>
                 `<div class="metric"><div class="between"><b>${i + 1}-й выбор</b><span>${num(v)} · ${pct(v, s.valid)}%</span></div>${bar(pct(v, s.valid))}</div>`,
             )
             .join("") +
           `<p>Исключено вариантов из-за ограничений · ${s.excluded}</p><a class="link" href="/export/allocation">${icon("download")}Скачать расчёт CSV</a>`
         : "<p>Расчёт формирует предварительные списки и сохраняет исходные данные. До публикации можно изменить лимиты и повторить расчёт.</p>") +
       `<div class="actions">${D.published ? button("transfer", "Перевести студента", "arrow-left-right") : button("preview", r ? "Пересчитать" : "Рассчитать", "play") + (r ? button("publishAsk", "Опубликовать", "check", "outline") : "")}</div>`,
   )}
   ${panel(head("Правила распределения") + `<p>Приём заявок до ${date(D.deadline)}. Публикация закрывает набор досрочно, если срок ещё не наступил.</p><ol><li>Проверка допуска и пересечений с обязательными парами.</li><li>Максимальное число зачисленных с учётом вместимости.</li><li>Максимум первых выборов, затем вторых и третьих.</li><li>При равенстве — воспроизводимая жеребьёвка.</li></ol>` + link("groups", "Настроить группы"))}</div><div style="margin-top:22px">${comparison(s)}</div>`
  );
}
async function sample() {
  const r = await api("example");
  modal(
    "Пять студентов и три группы",
    `<p>В группах А и Б по два места, в группе В одно. Перебраны все 120 порядков последовательной записи.</p>
   <div class="stats">${stat("Все зачислены", r.full + " / 120", "check", "green") + stat("Один без места", r.missed + " / 120", "circle-alert", "amber")}</div>` +
      head("Совместное распределение", badge(Object.keys(r.joint).length + " из 5", "green")) +
      table(
        ["Студент", "Выбор", "Группа", "Приоритет"],
        Object.entries(r.requests).map(([k, v]) => [
          k,
          v.map((x) => x[0]).join(" → "),
          r.joint[k][0],
          r.joint[k][1],
        ]),
      ) +
      "<p>Четверо получили первый выбор. Второй вариант одного участника освободил место для студента № 3. Доли относятся только к этому примеру.</p>",
    true,
  );
}
function audit() {
  return (
    title("Журнал действий", "Последние 100 записей") +
    panel(
      table(
        ["Дата и время", "Инициатор", "Действие", "Изменения"],
        D.audit.map((a) => [
          new Date(a.created).toLocaleString("ru-RU", { timeZone: "Europe/Moscow" }),
          h(a.actor__name),
          h(a.action),
          `<div class="wrap">${h(a.detail)}</div>`,
        ]),
      ),
    )
  );
}
function list() {
  if ($("#list"))
    $("#list").innerHTML = { catalog: courseList, groups: groupList, reports: reportList }[page]();
}
async function navigate(to, reset = true) {
  $("#dialog").close();
  document.body.classList.remove("show");
  if (reset) {
    search = filter = studentQuery = "";
    offset = 0;
    if (to !== page) {
      groupId = D.groups?.[0]?.id;
      lessonId = null;
      week = shift(D.today, -dow(D.today));
    }
  }
  page = to;
  const html = await {
    available: availablePage,
    home: role === "student" ? overview : staffHome,
    catalog,
    request: requestPage,
    calendar,
    progress,
    messages: notifications,
    journal: journalPage,
    reports,
    groups: groupsPage,
    students,
    allocation,
    audit,
    database,
    research: researchPage,
    planner: plannerPage,
    monitor: monitorPage,
    tasks: tasksPage,
  }[page]();
  $("#app").innerHTML = shell();
  $("main").innerHTML = html;
  list();
  if (reset) window.scrollTo(0, 0);
}
function roleDialog() {
  if (!D.demo) return accountProfile();
  modal(
    "Демонстрационные кабинеты",
    `<p>Вымышленные учебные данные. Изменения сохраняются в общей локальной базе.</p>` +
      Object.keys(roles)
        .map(
          (r, i) =>
            `<button class="item" data-act="switch" data-id="${r}">${tile(roleIcons[r], tones[i])}<div class="grow"><b>${roles[r]}</b><small>${["Илья Соколов · S100001", "Алексей Волков · T001", "Елена Белова · A001"][i]}</small></div>${icon(role === r ? "check" : "chevron-right")}</button>`,
        )
        .join("") +
      button("account-out", "Выйти из демо", "log-out", "outline") +
      button("account-register", "Создать аккаунт", "plus", "primary"),
  );
}
const ask = (title, text, act, label, id = "") =>
  modal(
    title,
    `<p>${text}</p><div class="actions">${button(act, label, "", "primary", id)}${button("close", "Назад", "", "outline")}</div>`,
  );
async function click(act, id, el) {
  if (act.startsWith("roster-")) return rosterClick(act, id, el);
  if (act.startsWith("account-")) return accountClick(act, id);
  if (act.startsWith("plan-")) return plannerClick(act, id);
  if (act.startsWith("lab-")) return researchClick(act, id);
  if (act.startsWith("task-") || act.startsWith("monitor-")) return followupClick(act, id);
  const n = +id;
  switch (act) {
    case "menu":
      document.body.classList.toggle("show");
      break;
    case "close":
      $("#dialog").close();
      break;
    case "nav":
      return navigate(id);
    case "role":
      roleDialog();
      break;
    case "switch":
      await api("demo", { role: id });
      await reload();
      groupId = D.groups?.[0]?.id;
      lessonId = null;
      return navigate("home");
    case "course":
      pickCourse(n);
      break;
    case "choose": {
      const scroll = $("#dialog").scrollTop;
      if (choices.includes(n)) choices = choices.filter((x) => x !== n);
      else if (choices.length < 3) choices.push(n);
      else return toast("Можно выбрать только три группы");
      pickCourse(subject);
      $("#dialog").scrollTop = scroll;
      $("main").innerHTML = catalog();
      list();
      break;
    }
    case "remove":
      choices.splice(n, 1);
      return navigate(page, false);
    case "up":
    case "down": {
      const to = n + (act === "up" ? -1 : 1);
      [choices[n], choices[to]] = [choices[to], choices[n]];
      return navigate(page, false);
    }
    case "apply":
      return save("apply", { choices }, "Заявка сохранена");
    case "withdraw":
      return ask(
        "Отозвать заявку?",
        "Все приоритеты будут сняты. До закрытия набора можно подать новую заявку.",
        "withdrawYes",
        "Отозвать",
      );
    case "withdrawYes":
      return save("apply", { choices: [] }, "Заявка отозвана");
    case "prev":
    case "next":
    case "today":
      week = act === "today" ? shift(D.today, -dow(D.today)) : shift(week, act === "next" ? 7 : -7);
      return navigate(page, false);
    case "nearest": {
      const l = upcoming(calendarItems)[0];
      if (!l) return toast("Предстоящих занятий нет");
      week = shift(l.day, -dow(l.day));
      return navigate(page, false);
    }
    case "day":
      modal(date(id), lessonRows(calendarItems.filter((l) => l.day === id)), true);
      break;
    case "detail":
      lessonModal(id);
      break;
    case "cancelAsk":
      return ask(
        "Отменить занятие?",
        "Студенты получат уведомления об отмене.",
        "cancelYes",
        "Отменить занятие",
        id,
      );
    case "cancelYes":
      return save("lesson", { id, cancel: true }, "Занятие отменено");
    case "compose":
      compose(id);
      break;
    case "notice":
      openNotice(id);
      break;
    case "read":
    case "readOne":
      return save("read", { id }, "Уведомления обновлены");
    case "teach":
    case "openJournal":
      groupId = act === "teach" ? n : D.lessons.find((l) => l.id === n).group;
      lessonId = act === "teach" ? null : n;
      return navigate("journal", false);
    case "all":
      $$(".mark").forEach((e) => (e.value = "present"));
      break;
    case "record":
    case "confirmClear":
      if (
        act === "record" &&
        journal.scores.some((r) => scores[r.standard_id]?.[r.student_id] === "")
      ) {
        return ask(
          "Снять результат?",
          "Очищенные результаты будут удалены из журнала. Корректировка сохранится в истории действий.",
          "confirmClear",
          "Подтвердить",
        );
      }
      return save(
        "save",
        {
          id: lessonId,
          confirmClear: act === "confirmClear",
          marks: Object.fromEntries($$(".mark").map((e) => [e.dataset.student, e.value])),
          scores,
        },
        "Журнал сохранён",
      );
    case "print":
      window.print();
      break;
    case "editCourse":
      editCourse();
      break;
    case "addGroup":
    case "editGroup":
      editGroup(id);
      break;
    case "prevPage":
    case "nextPage":
      offset += act === "nextPage" ? 40 : -40;
      return navigate(page, false);
    case "transfer":
      return transfer(id);
    case "schema":
      return showSchema(n);
    case "import":
      return importDialog();
    case "example":
      return sample();
    case "preview":
      el.textContent = "Идёт расчёт…";
      try {
        await save("preview", {}, "Предварительный расчёт готов");
      } finally {
        el.textContent = "Рассчитать";
      }
      break;
    case "publishAsk":
      return ask(
        "Опубликовать списки?",
        "Набор завершится. Студенты получат уведомления. Дальнейшие переводы выполняются индивидуально с записью основания.",
        "publish",
        "Опубликовать",
      );
    case "publish":
      return save("publish", { id: D.run.id }, "Списки опубликованы");
  }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (!b) return;
  guard(() => click(b.dataset.act, b.dataset.id, b));
});
document.addEventListener("input", ({ target: e }) => {
  if (e.id === "search") {
    search = e.value;
    list();
  }
  if (e.classList.contains("score")) (scores[chosenStandard] ??= {})[e.dataset.student] = e.value;
});
document.addEventListener("change", ({ target: e }) => {
  if (e.id === "filter" || e.id === "courseFilter") {
    filter = e.value;
    if (page === "groups") $("main").innerHTML = groupsPage();
    list();
  }
  if (e.id === "groupSelect" || e.id === "lessonSelect") {
    if (e.id === "groupSelect") {
      groupId = +e.value;
      lessonId = null;
    } else lessonId = +e.value;
    guard(() => navigate(page, false));
  }
  if (e.id === "standard") {
    chosenStandard = e.value;
    $$(".score").forEach((x) => (x.value = scores[chosenStandard]?.[x.dataset.student] ?? ""));
  }
});
document.addEventListener("submit", (e) => {
  e.preventDefault();
  const d = Object.fromEntries(new FormData(e.target));
  guard(async () => {
    if (["verify-ticket", "signup", "signin"].includes(e.target.getAttribute("id")))
      return authenticateForm(e.target, d);
    if (e.target.getAttribute("id") === "studySetup") return launchStudy(d);
    if (e.target.getAttribute("id") === "taskIssue") return sendTask(d);
    if (e.target.getAttribute("id") === "taskUpdate") return updateTask(d);
    switch (e.target.getAttribute("id")) {
      case "lookup":
        studentQuery = d.query;
        offset = 0;
        return navigate("students", false);
      case "editLesson":
        return save("lesson", d, "Расписание обновлено");
      case "send":
        return save("send", d, "Сообщение отправлено");
      case "courseForm":
        return save("course", { ...d, adaptive: d.adaptive === "1" }, "Курс сохранён");
      case "groupForm":
        return save("group", { ...d, opened: d.opened === "1" }, "Группа сохранена");
      case "transferForm":
        return save("transfer", d, "Зачисление обновлено");
      case "lookupTransfer":
        return transfer(d.number);
      case "importForm": {
        if (d.file.size > 600000) return toast("Максимальный размер файла 600 КБ");
        const result = await api("import", { text: await d.file.text() });
        await reload();
        await navigate("students");
        toast("Добавлено студентов · " + result.added);
        break;
      }
    }
  });
});
guard(startAccount);

const tableTitles = {
  plannerprofile: "Настройки подбора",
  experiment: "Эксперименты",
  studytask: "Индивидуальные задания",
  taskevent: "История заданий",
  faculty: "Факультеты",
  cohort: "Академические группы",
  person: "Пользователи",
  term: "Семестры",
  course: "Курсы",
  room: "Площадки",
  section: "Спортивные группы",
  block: "Обязательные пары",
  application: "Заявки",
  preference: "Приоритеты",
  enrollment: "Зачисления",
  lesson: "Занятия",
  attendance: "Посещаемость",
  standard: "Нормативы",
  result: "Результаты",
  message: "Уведомления",
  audit: "Журнал действий",
  run: "Расчёты",
};
let dbTables;
const dbTitle = (t) => tableTitles[t.name.slice(6)];
async function database() {
  const data = await api("database");
  dbTables = data.tables.sort((a, b) => b.count - a.count);
  return (
    title(
      "База данных",
      data.engine === "sqlite3" ? "SQLite · локальная база" : "PostgreSQL",
      button("print", "Печать", "printer", "outline"),
    ) +
    `<div class="stats">${
      stat("Предметные таблицы", dbTables.length, "database") +
      stat("Записи", num(dbTables.reduce((n, t) => n + t.count, 0)), "layers", "purple") +
      stat(
        "Внешние ключи",
        dbTables.flatMap((t) => t.fields).filter((f) => f[2]).length,
        "arrow-left-right",
        "green",
      ) +
      stat("Поля", dbTables.flatMap((t) => t.fields).length, "list-checks", "amber")
    }</div>` +
    panel(
      head("Структура данных") +
        table(
          ["Сущность", "Имя таблицы", "Записи", "Поля", "Связи", ""],
          dbTables.map((t, i) => [
            button("schema", dbTitle(t), "", "link", i),
            h(t.name),
            num(t.count),
            t.fields.length,
            t.fields.filter((f) => f[2]).length,
            square("schema", "chevron-right", "Открыть структуру", i),
          ]),
        ),
    )
  );
}
function showSchema(n) {
  const t = dbTables[n];
  modal(
    dbTitle(t),
    `<p>${h(t.name)} · ${num(t.count)} записей</p>` +
      table(
        ["Поле", "Тип Django", "Ключ или связь"],
        t.fields.map(([name, type, ref, pk]) => [
          h(name),
          h(type),
          pk ? badge("Первичный") : h(ref) || "—",
        ]),
      ),
    true,
  );
}
function importDialog() {
  modal(
    "Импорт студентов",
    `<p>Только вымышленные данные. Формат CSV в UTF-8, разделитель — точка с запятой. До 2 000 строк. Группа должна быть в справочнике. Допуск 0 — общий, 1 — адаптивный.</p>
  <a href="/static/students.csv" download class="link">${icon("download")}Скачать пример CSV</a>` +
      form(
        "importForm",
        field("Учебный список", input("file", "", "file", 'accept=".csv"')),
        "Загрузить студентов",
      ),
  );
}
