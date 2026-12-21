"use strict";

const taskColors = {
  open: "blue",
  submitted: "purple",
  revise: "amber",
  done: "green",
  cancelled: "gray",
};
const taskLabels = {
  open: "Выдано",
  submitted: "На проверке",
  revise: "На доработке",
  done: "Принято",
  cancelled: "Отменено",
};
const taskVerbs = {
  submit: "Отправить работу",
  accept: "Принять",
  revise: "Вернуть на доработку",
  comment: "Комментарий",
  cancel: "Отменить задание",
  extend: "Продлить срок",
};
const taskPrompts = {
  submit: "Текст выполненной работы",
  accept: "Итоговый отзыв",
  revise: "Что нужно доработать",
  comment: "Сообщение",
  cancel: "Основание отмены",
  extend: "Причина продления",
};
let monitorData;
let selectedStudent;
let selectedProfile;
let monitorThreshold = 80;
let taskData;
let activeTask;
let taskStatus = "";
let taskPage = 0;

function showRate(value) {
  return value === null ? "—" : studyNumber(value, 1) + "%";
}

function rateBadge(s) {
  if (!s.marked) return badge("Нет отметок", "gray");
  return badge(showRate(s.rate), s.attention ? "amber" : "green");
}

function taskBadge(state) {
  return badge(taskLabels[state], taskColors[state]);
}

async function monitorPage() {
  if (!D.groups.length) return empty("Нет групп в текущем семестре");
  if (!D.groups.some((g) => g.id == groupId)) groupId = D.groups[0].id;
  monitorData = await api("monitor-overview", { group: groupId, threshold: monitorThreshold });
  const group = D.groups.find((g) => g.id == groupId);
  const filterOptions = [
    [60, "Менее 60%"],
    [70, "Менее 70%"],
    [75, "Менее 75%"],
    [80, "Менее 80%"],
    [85, "Менее 85%"],
    [90, "Менее 90%"],
    [100, "Менее 100%"],
  ];
  return (
    title(
      "Мониторинг группы",
      h(group.teacher) + " · " + D.current,
      button("print", "Печать", "printer", "outline"),
    ) +
    `<div class="tools">
      ${field("Спортивная группа", groupSelect(D.groups, groupId, "monitorGroup"))}
      ${field("Порог посещаемости", select("monitorThreshold", filterOptions, monitorThreshold))}
    </div>
    <div class="stats">
      ${stat("Посещаемость", showRate(monitorData.rate), "chart-pie")}
      ${stat("Ниже порога", monitorData.below, "circle-alert", "amber")}
      ${stat("Нет отметок", monitorData.missing, "clipboard-list", "purple")}
      ${stat("Открытые задания", monitorData.open, "list-checks", "green")}
    </div>
    <div class="stack">
      ${panel(
        head("Динамика посещаемости", badge(monitorData.trend.length + " занятий", "gray")) +
          monitorChart(monitorData.trend) +
          `<p>Нажмите на столбец для просмотра занятия. Отсутствие отметки не считается пропуском. Отменённые занятия исключены.</p>`,
      )}
      ${panel(
        head("Студенты", badge(monitorData.students.length + " чел.")) +
          `<div class="tools">${input("monitorName", "", "search", 'id="monitorName" placeholder="Студент, группа или билет"')}
        ${select("monitorFilter", [
          ["all", "Все студенты"],
          ["attention", "Ниже порога"],
          ["absent", "Есть пропуски"],
          ["streak", "Два пропуска подряд"],
          ["pending", "Есть активные задания"],
          ["none", "Неполный журнал"],
        ])}</div>
        <div id="monitorList">${monitorTable("", "all")}</div>`,
      )}
    </div>`
  );
}

function monitorChart(trend) {
  if (!trend.length) return empty("Прошедших занятий нет");
  return `<div class="trend-scroll"><div class="trend">
    ${trend
      .map((item, i) => {
        const tone =
          item.rate === null ? "missing" : item.rate < monitorThreshold ? "low" : "regular";
        const tooltip =
          date(item.day) +
          " · " +
          showRate(item.rate) +
          " · " +
          item.present +
          " из " +
          item.marked;
        return `<button type="button" class="trend-point ${tone}" data-act="monitor-lesson" data-id="${i}"
              aria-label="${tooltip}" title="${tooltip}">
              <span style="height:${Math.max(item.rate || 0, 2)}%"></span>
              <small>${i + 1}</small>
              </button>`;
      })
      .join("")}
    <div class="threshold" style="bottom:${monitorThreshold}%"><span>${monitorThreshold}%</span></div>
  </div></div>`;
}

function monitorTable(query, filter) {
  const students = monitorData.students.filter((s) => {
    if (!textSearch(s.name + " " + s.cohort + " " + s.number, query)) return false;
    switch (filter) {
      case "attention":
        return s.attention;
      case "absent":
        return s.absent + s.excused > 0;
      case "streak":
        return s.longest >= 2;
      case "pending":
        return s.open > 0;
      case "none":
        return s.missing > 0;
      default:
        return true;
    }
  });
  if (!students.length) return empty("Список пуст. Измените условия поиска.");
  return table(
    ["Студент", "Посещаемость", "Часы", "Пропуски", "Уважит.", "Последние 4", "Задания", ""],
    students.map((s) => [
      button("monitor-person", h(s.name), "", "link", s.id) +
        `<small>${h(s.cohort)} · ${h(s.number)}</small>`,
      rateBadge(s),
      s.hours,
      s.absent,
      s.excused,
      s.recentCount ? s.recent + " / " + s.recentCount : "—",
      s.open ? badge(s.open, "purple") : "—",
      square("monitor-person", "chevron-right", "Открыть карточку", s.id),
    ]),
  );
}

function refreshMonitorList() {
  $("#monitorList").innerHTML = monitorTable($("#monitorName").value, $("#monitorFilter").value);
}

function showLessonBreakdown(index) {
  const lesson = monitorData.trend[index];
  const students = monitorData.students
    .filter((s) => s.history[index] !== "before")
    .map((s) => ({ ...s, mark: s.history[index] }));
  const counts = [
    ["Присутствовали", "present"],
    ["Опоздали", "late"],
    ["Не пришли", "absent"],
    ["Уважительная причина", "excused"],
    ["Без отметки", null],
  ];
  const rows = students.filter((s) => s.mark !== "present");
  modal(
    date(lesson.day) + " · " + lesson.time,
    `<p>${h(lesson.topic)}</p>` +
      counts
        .map(
          ([label, mark]) =>
            `<div class="pair"><span>${label}</span><b>${students.filter((s) => s.mark === mark).length}</b></div>`,
        )
        .join("") +
      (role === "teacher"
        ? button("monitor-journal", "Открыть занятие", "notebook-tabs", "soft", lesson.id)
        : "") +
      (rows.length
        ? table(
            ["Студент", "Отметка"],
            rows.map((s) => [
              button("monitor-person", h(s.name), "", "link", s.id),
              s.mark ? badge(marks[s.mark], markTone[s.mark]) : badge("Без отметки", "gray"),
            ]),
          )
        : ""),
    true,
  );
}

function attendanceStrip(student) {
  return `<div class="attendance-strip">${student.history
    .map((mark, i) => {
      const tooltip =
        date(monitorData.trend[i].day) +
        " · " +
        (mark === "before" ? "До зачисления" : marks[mark] || "Нет отметки");
      return `<button data-act="monitor-lesson" data-id="${i}" class="${markTone[mark] || "no-data"}"
      title="${tooltip}" aria-label="${tooltip}">${i + 1}</button>`;
    })
    .join("")}</div>`;
}

function resultSummary(results) {
  if (!results.length) return empty("Нет результатов упражнений");
  return results
    .map((item) => {
      const first = item.values[0].value;
      const last = item.values.at(-1).value;
      const diff = Math.round((last - first) * 100) / 100;
      const better = item.higher ? diff > 0 : diff < 0;
      const met = item.higher ? last >= item.target : last <= item.target;
      return `<details class="exercise">
      <summary>${h(item.name)} · ${last} ${h(item.unit)}
      ${item.values.length > 1 ? badge((diff > 0 ? "+" : "") + studyNumber(diff), diff === 0 ? "gray" : better ? "green" : "amber") : ""}
      </summary>
      <p>Учебная цель · ${item.higher ? "от" : "до"} ${item.target} ${h(item.unit)} · ${met ? "выполнена" : "в процессе"}</p>
      ${table(
        ["Занятие", "Результат"],
        item.values.map((r) => [date(r.day), r.value + " " + h(item.unit)]),
      )}
    </details>`;
    })
    .join("");
}

function missedList(rows) {
  if (!rows.length) return "<p>Пропусков нет.</p>";
  return rows
    .map(
      (m) => `<div class="pair missed-row">
     <div class="grow"><b>${date(m.day)}</b><small>${h(m.topic)}</small></div>
     ${badge(marks[m.status], markTone[m.status])}
     ${
       m.assigned
         ? badge("Есть задание", "purple")
         : role === "teacher"
           ? square("task-new", "plus", "Выдать задание по пропуску", m.id)
           : ""
     }
    </div>`,
    )
    .join("");
}

async function openProfile(id) {
  selectedStudent = monitorData.students.find((s) => s.id == id);
  selectedProfile = await api("monitor-student", { group: groupId, student: id });
  displayProfile();
}

function displayProfile() {
  const s = selectedStudent;
  const detail = selectedProfile;
  modal(
    h(s.name),
    `<p>${h(s.cohort)} · ${h(s.number)} · ${s.hours} акад. ч.</p>` +
      head("Посещаемость", rateBadge(s)) +
      attendanceStrip(s) +
      `<p>Посещено ${s.present} из ${s.marked}. Максимум пропусков без уважительной причины подряд — ${s.longest}.</p>` +
      head(
        "Пропуски",
        role === "teacher" ? button("task-new", "Выдать задание", "plus", "soft") : "",
      ) +
      missedList(detail.missed) +
      `<h3>Результаты упражнений</h3>` +
      resultSummary(detail.results) +
      (detail.tasks.length
        ? `<h3>Задания</h3>` +
          detail.tasks
            .map(
              (task) => `<div class="pair">
      ${button("task-detail", h(task.title), "", "link", task.id)}
      ${taskBadge(task.state)}</div>`,
            )
            .join("")
        : ""),
    true,
  );
}

function newTask(lesson) {
  const missed = selectedProfile.missed.filter((m) => !m.assigned);
  const items = [
    ["", "Без привязки к занятию"],
    ...missed.map((m) => [m.id, date(m.day) + " · " + m.topic]),
  ];
  const templates = [
    ["custom", "Своё задание"],
    ["review", "Анализ техники"],
    ["rules", "Правила и судейство"],
    ["project", "Разбор тренировочного занятия"],
  ];
  modal(
    "Индивидуальное задание",
    `<p>${h(selectedStudent.name)} · ${h(selectedStudent.number)}</p>` +
      form(
        "taskIssue",
        input("student", selectedStudent.id, "hidden") +
          input("group", groupId, "hidden") +
          field("Связанный пропуск", select("lesson", items, lesson)) +
          field("Шаблон", select("taskTemplate", templates)) +
          field("Тема", input("title", "", "text", 'maxlength="120"')) +
          field("Инструкция", '<textarea name="body" maxlength="2500" required></textarea>') +
          field(
            "Срок выполнения",
            input(
              "deadline",
              shift(D.today, 7),
              "date",
              `min="${D.today}" max="${shift(D.today, 120)}"`,
            ),
          ) +
          "<small>Задание появится в кабинете студента. Отметка о посещении не изменится.</small>",
        "Выдать и уведомить",
      ) +
      button("monitor-back", "К карточке студента", "arrow-left", "link"),
  );
}

function fillTaskTemplate(key) {
  const templates = {
    custom: ["", ""],
    review: [
      "Разбор техники упражнения",
      "Выберите одно упражнение из изученной темы. Опишите его основные фазы, назовите две типичные ошибки и объясните, как их заметить.",
    ],
    rules: [
      "Разбор правил соревнований",
      "Рассмотрите одну игровую ситуацию. Укажите применимое правило, объясните решение судьи и приведите источник.",
    ],
    project: [
      "Структура учебного занятия",
      "По материалам курса выделите этапы занятия и объясните назначение каждого этапа. Сформулируйте два вопроса для обсуждения с преподавателем.",
    ],
  };
  const [name, body] = templates[key];
  $("#taskIssue input[name=title]").value = name;
  $("#taskIssue textarea").value = body;
}

async function sendTask(data) {
  const result = await api("task-issue", data);
  await reload();
  $("#dialog").close();
  await navigate("monitor", false);
  await showTask(result.id);
  taskNotice("Студент получил уведомление");
}

async function tasksPage() {
  taskData = await api("task-list");
  taskPage = 0;
  taskStatus = "";
  const { counts, late, items } = taskData;
  const description =
    role === "student"
      ? "Отправляйте работы и следите за комментариями преподавателя."
      : role === "teacher"
        ? "Выдавайте задания из карточки студента в разделе «Мониторинг»."
        : "Работы по всем группам текущего стенда.";
  const filters = [["", "Все статусы"], ["overdue", "Срок истёк"], ...Object.entries(taskLabels)];
  const shortcuts =
    role !== "student" ? button("nav", "Мониторинг", "chart-column", "outline", "monitor") : "";
  return (
    title("Индивидуальные задания", description, shortcuts) +
    `<div class="stats">
     ${stat("В работе", (counts.open || 0) + (counts.revise || 0), "book-open")}
     ${stat("На проверке", counts.submitted || 0, "clipboard-list", "purple")}
     ${stat("Срок истёк", late, "clock", "amber")}
     ${stat("Принято", counts.done || 0, "circle-check", "green")}
    </div>` +
    panel(
      head("Список заданий", badge(num(items.length), "gray")) +
        `<div class="tools">
      ${input("taskQuery", "", "search", 'id="taskQuery" placeholder="Тема, имя, группа или билет"')}
      ${select("taskStatus", filters, taskStatus)}</div>
      <div id="taskRows">${taskRows("")}</div>`,
    )
  );
}

function taskRows(query) {
  const rows = taskData.items.filter((task) => {
    if (taskStatus === "overdue" && !task.overdue) return false;
    if (taskStatus && taskStatus !== "overdue" && task.state !== taskStatus) return false;
    const text = [task.title, task.student, task.teacher, task.group, task.number].join(" ");
    return textSearch(text, query);
  });
  if (!rows.length) return empty("Заданий по этим условиям нет");
  const size = 20;
  const pages = Math.ceil(rows.length / size);
  taskPage = Math.min(Math.max(0, taskPage), pages - 1);
  const visible = rows.slice(taskPage * size, (taskPage + 1) * size);
  return (
    visible
      .map(
        (
          task,
        ) => `<button type="button" class="item task-row" data-act="task-detail" data-id="${task.id}">
    ${tile(task.state === "done" ? "check-check" : "clipboard-list", taskColors[task.state])}
    <div class="grow">
    <b>${h(task.title)}</b>
    <small>${h(task.group)} · ${h(role === "student" ? task.teacher : task.student)} · до ${date(task.deadline)}</small>
    </div>
    ${task.overdue ? badge("Срок истёк", "red") : ""}
    ${taskBadge(task.state)}
    ${icon("chevron-right", 17)}
  </button>`,
      )
      .join("") +
    (pages > 1
      ? `<div class="actions">
     ${taskPage ? square("task-previous", "chevron-left", "Назад") : ""}
     ${taskPage + 1} / ${pages}
     ${taskPage + 1 < pages ? square("task-next", "chevron-right", "Далее") : ""}
  </div>`
      : "")
  );
}

async function showTask(id) {
  activeTask = await api("task-detail", { id });
  const { task, history, body, actions } = activeTask;
  const verbs = actions.map((a) => [a, taskVerbs[a]]);
  modal(
    "Задание № " + task.id,
    `<div class="between"><b>${h(task.group)} · ${h(task.course)}</b>${taskBadge(task.state)}</div>
    <h3>${h(task.title)}</h3>
    <p>${h(task.student)} · ${h(task.number)}<br>Преподаватель · ${h(task.teacher)}</p>
    <div class="brief">${h(body)}</div>
    <div class="pair">Срок выполнения <b>${date(task.deadline)}</b></div>
    ${task.lesson ? `<div class="pair">Связанный пропуск <b>${date(task.lesson)}</b></div>` : ""}
    ${task.overdue ? badge("Можно отправить работу после срока", "amber") : ""}
    <h3>История</h3>
    <div class="events">${history
      .map(
        (e) => `<article>
       <b>${h(e.label)}</b>
       <small>${h(e.name)} · ${e.time}</small>
       <div class="event-body">${h(e.text)}</div>
    </article>`,
      )
      .join("")}</div>` +
      (actions.length
        ? form(
            "taskUpdate",
            input("id", task.id, "hidden") +
              input("version", task.version, "hidden") +
              field("Действие", select("taskAction", verbs)) +
              '<div id="taskFields"></div>',
            "Отправить",
          )
        : "") +
      (page === "monitor"
        ? button("monitor-person", "К студенту", "arrow-left", "link", selectedStudent.id)
        : ""),
    true,
  );
  if (actions.length) actionFields(actions[0]);
}

function actionFields(action) {
  const previous = $("#taskFields textarea")?.value || "";
  const minimum = shift(activeTask.task.deadline, 1);
  const start = minimum > D.today ? minimum : D.today;
  const end = shift(D.today, 120);
  $("#taskFields").innerHTML =
    (action === "extend"
      ? field("Новый срок", input("deadline", start, "date", `min="${start}" max="${end}"`))
      : "") +
    field(
      taskPrompts[action],
      `<textarea name="text" required maxlength="3000">${h(previous)}</textarea>`,
    ) +
    (["cancel", "accept"].includes(action)
      ? "<small>Это действие закроет задание. История сохранится.</small>"
      : "");
  $("#taskUpdate button.primary").textContent =
    action === "comment" ? "Отправить комментарий" : taskVerbs[action];
}

async function updateTask(params) {
  const result = await api("task-update", { ...params, action: params.taskAction });
  await reload();
  await navigate(page, false);
  await showTask(result.id);
  taskNotice("Изменения сохранены");
}

function taskNotice(text) {
  const notice = document.createElement("p");
  notice.className = "badge green";
  notice.setAttribute("role", "status");
  notice.textContent = text;
  $("#dialog .between").after(notice);
}

function followupClick(action, id) {
  switch (action) {
    case "monitor-person":
      return openProfile(id);
    case "monitor-back":
      return displayProfile();
    case "monitor-lesson":
      return showLessonBreakdown(+id);
    case "monitor-journal":
      lessonId = +id;
      return navigate("journal", false);
    case "task-detail":
      return showTask(id);
    case "task-new":
      return newTask(id);
    case "task-next":
    case "task-previous":
      taskPage += action === "task-next" ? 1 : -1;
      $("#taskRows").innerHTML = taskRows($("#taskQuery").value);
      break;
  }
}

document.addEventListener("input", ({ target }) => {
  if (target.id === "monitorName") refreshMonitorList();
  if (target.id === "taskQuery") {
    taskPage = 0;
    $("#taskRows").innerHTML = taskRows(target.value);
  }
});

document.addEventListener("change", ({ target }) => {
  switch (target.id) {
    case "monitorGroup":
      groupId = +target.value;
      return guard(() => navigate("monitor", false));
    case "monitorThreshold":
      monitorThreshold = +target.value;
      return guard(() => navigate("monitor", false));
    case "monitorFilter":
      return refreshMonitorList();
    case "taskTemplate":
      return fillTaskTemplate(target.value);
    case "taskAction":
      return actionFields(target.value);
    case "taskStatus":
      taskPage = 0;
      taskStatus = target.value;
      $("#taskRows").innerHTML = taskRows($("#taskQuery").value);
      break;
  }
});
