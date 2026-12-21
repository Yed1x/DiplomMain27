"use strict";

let welcome,
  available,
  availableCourse = "",
  availableQuery = "",
  availableDay = "";

async function startAccount() {
  welcome = await api("welcome");
  if (!welcome.signedIn) return renderAccess(location.hash === "#register");
  await enterPortal();
}

async function enterPortal() {
  await reload();
  groupId = D.groups?.[0]?.id;
  lessonId = null;
  week = shift(D.today, -dow(D.today));
  await navigate(role === "student" && !D.mine.length ? "available" : "home");
}

const credentials = new WeakMap();

function renderAccess(signup, verified = null, proof = null) {
  const checking = signup && !verified;
  const action = checking ? "verify-ticket" : signup ? "signup" : "signin";
  const login = field(
    "Логин",
    input(
      "username",
      "",
      "text",
      'autocomplete="username" maxlength="32" placeholder="Например, student27"',
    ),
  );
  const password = field(
    "Пароль",
    input(
      "password",
      "",
      "password",
      signup
        ? 'autocomplete="new-password" minlength="10" maxlength="128" placeholder="Не менее 10 символов"'
        : 'autocomplete="current-password" maxlength="128" placeholder="Введите пароль"',
    ),
  );
  const signupFields = checking
    ? field(
        "Номер студенческого билета",
        input(
          "number",
          "",
          "text",
          'autocomplete="off" spellcheck="false" maxlength="20" placeholder="Например, TST20001"',
        ),
      ) +
      field(
        "Код активации",
        input(
          "code",
          "",
          "text",
          'autocomplete="one-time-code" maxlength="64" spellcheck="false" placeholder="XXXXX-XXXXX-XXXXX-XXXXX"',
        ),
      )
    : verified
      ? `<div class="verified-student">${icon("check")}<div><b>${h(verified.name)}</b>
        <small>Группа ${h(verified.cohort)} · Билет ${h(verified.number)}</small></div>
        ${button("account-signup", "Изменить", "", "link")}</div>` +
        login +
        password +
        field(
          "Повторите пароль",
          input(
            "repeat",
            "",
            "password",
            'autocomplete="new-password" maxlength="128" minlength="10"',
          ),
        )
      : login + password;
  $("#app").innerHTML = `<main class="access">
    <section class="gateway">
      <div class="access-art"><div class="brand"><img src="/static/logo.svg" alt="">ТЕМП</div>
      <h2>Физкультура<br>по твоему расписанию</h2>
      <p>Элективные курсы МУИВ</p></div>
      <div class="access-form">
       <div class="lab-tabs">
       ${button("account-login", "Вход", "", signup ? "" : "current")}
       ${button("account-signup", "Регистрация", "", signup ? "current" : "")}
       </div>
       <h1>${checking ? "Проверка билета" : signup ? "Аккаунт студента" : "Личный кабинет"}</h1>
       <p>${checking ? "Шаг 1 из 2 · Введите номер билета и одноразовый код из деканата. Группу определим по списку." : signup ? "Шаг 2 из 2 · Проверьте имя и группу, затем задайте логин и пароль." : "Войдите, чтобы выбрать группу и посмотреть расписание."}</p>
       ${form(action, signupFields + '<div role="alert" id="accessError"></div>', checking ? "Проверить билет" : signup ? "Создать аккаунт" : "Войти")}
       ${checking ? '<small class="access-help">Код действует 24 часа. За новым кодом обратитесь в деканат.</small>' : signup ? "" : button("account-signup", "Создать аккаунт студента", "plus", "link")}
       <small class="fineprint">Учебный стенд. Используйте вымышленные данные и отдельный пароль.</small>
      </div>
    </section>
  </main>`;
  if (verified) {
    credentials.set($("#signup"), proof);
    $("#signup input").focus();
  }
}

async function authenticateForm(node, values) {
  const action = node.getAttribute("id");
  const submit = node.querySelector("button.primary");
  $("#accessError").textContent = "";
  submit.disabled = true;
  try {
    const result = await api(action, { ...values, ...credentials.get(node) });
    if (action === "verify-ticket") {
      node.reset();
      return renderAccess(true, result, values);
    }
    credentials.delete(node);
    node.reset();
    history.replaceState(null, "", location.pathname);
    await enterPortal();
  } catch (error) {
    if ($("#accessError")) $("#accessError").textContent = error.message;
    else throw error;
  } finally {
    submit.disabled = false;
  }
}

function accountProfile() {
  modal(
    "Мой аккаунт",
    [
      [roles[D.me.role], D.me.name],
      ["Логин", D.username],
      ...(D.me.role === "student"
        ? [
            ["Студенческий билет", D.me.number],
            ["Учебная группа", D.me.cohort],
            ["Спортивная группа", D.mine[0]?.code || "Не выбрана"],
          ]
        : []),
    ]
      .map(([label, v]) => `<div class="pair"><span>${label}</span><b>${h(v)}</b></div>`)
      .join("") + button("account-out", "Выйти из аккаунта", "log-out", "outline"),
  );
}

function welcomeStudent() {
  return (
    title("Привет, " + h(D.me.name.split(" ")[0]) + "!", D.current + " · " + h(D.me.cohort)) +
    `<div class="dashboard"><section class="hero"><div class="hero-content">
    <span class="pill"><i></i>Группа ${h(D.me.cohort)}</span>
    <h2>Выберите секцию</h2>
    <p>Свободные места на этот семестр</p>
    ${button("nav", "Доступные занятия", "arrow-right", "white", "available")}
    </div></section>
    ${panel(head("Уведомления", link("messages")) + noticeRows(D.messages.slice(0, 3)))}</div>`
  );
}

async function availablePage() {
  available = await api("open-sections");
  availableCourse = availableQuery = availableDay = "";
  const assigned = available.current;
  const intro = title(
    assigned ? "Моя спортивная группа" : "Доступные занятия",
    D.current + " · " + h(D.me.cohort) + " · " + h(D.me.number),
    button(
      "nav",
      assigned ? "Расписание" : "Следующий семестр",
      assigned ? "calendar-days" : "arrow-right",
      "outline",
      assigned ? "calendar" : "catalog",
    ),
  );
  if (assigned) {
    const group = available.groups[0];
    return (
      intro +
      `<div class="dashboard">${panel(
        head(h(group.title), badge(h(group.code), "green")) +
          groupInfo(group) +
          button("compose", "Написать преподавателю", "send", "soft", group.id),
      )}${panel(head("Ближайшие занятия") + agendaPreview(group))}</div>`
    );
  }
  const filters = `<div class="tools">
    ${input("openSearch", "", "search", 'id="openSearch" placeholder="Вид спорта, преподаватель, место"')}
    ${select("openCourse", [["", "Все направления"], ...D.courses.filter((c) => available.groups.some((g) => g.course === c.id)).map((c) => [c.id, c.title])])}
    ${select("openDay", [["", "Любой день"], ...days.slice(0, 6).map((label, i) => [i, label])])}
    </div>`;
  return (
    intro +
    `<div class="enroll-note">${tile("graduation-cap", "blue")}
      <div><b>Вы в академической группе ${h(D.me.cohort)}</b>
      <small>Выберите одну спортивную группу на текущий семестр. После записи занятия появятся в вашем расписании.</small></div>
    </div>` +
    filters +
    `<div id="openResults">${availableCards()}</div>`
  );
}

function availableCards() {
  const rows = available.groups.filter((group) => {
    if (availableCourse && group.course != availableCourse) return false;
    if (availableDay !== "" && !group.slots.some((slot) => Math.floor(slot / 5) === +availableDay))
      return false;
    return textSearch(
      [group.code, group.title, group.teacher, group.room].join(" "),
      availableQuery,
    );
  });
  const reasons = Object.entries(available.excluded);
  const stats = `<div class="between section-count"><b>Подходящих групп · ${rows.length}</b>
    ${reasons.length ? button("account-exclusions", "Как отобраны группы", "info", "link") : ""}</div>`;
  const grouped = D.courses
    .map((course) => ({
      course,
      sections: rows.filter((g) => g.course === course.id),
    }))
    .filter((item) => item.sections.length);
  if (!grouped.length)
    return (
      stats +
      empty(
        available.groups.length
          ? "Измените фильтры, чтобы увидеть больше вариантов."
          : "Сейчас нет подходящих открытых групп. Проверьте набор на следующий семестр.",
      )
    );
  return (
    stats +
    `<div class="cards">${grouped
      .map(({ course, sections }, i) => {
        const next = sections[0].next[0];
        return panel(
          `<div class="between">${tile(course.icon, tones[i % 6])}${badge(h(course.level), "gray")}</div>
      <h3>${h(course.title)}</h3>
      <p>${h(course.description)}</p>
      <div class="next-slot">${icon("clock", 16)}Ближайшее · ${short(next.day)}, ${next.time}</div>
      <div class="between"><span>Свободно мест · ${sections.reduce((n, g) => n + g.free, 0)}</span>
      ${button("account-groups", "Группы · " + sections.length + icon("chevron-right", 16), "", "link", course.id)}</div>`,
          "course",
        );
      })
      .join("")}</div>`
  );
}

function showOpenGroups(courseId) {
  const course = D.courses.find((c) => c.id == courseId);
  const groups = available.groups.filter(
    (g) =>
      g.course == courseId &&
      textSearch([g.code, g.title, g.teacher, g.room].join(" "), availableQuery) &&
      (availableDay === "" || g.slots.some((s) => Math.floor(s / 5) === +availableDay)),
  );
  modal(
    h(course.title),
    `<p>${h(course.description)}</p>` +
      groups
        .map(
          (g) => `<div class="pick item">
      <div class="grow"><b>${h(g.code)} · ${g.times}</b>
      <small>${h(g.teacher)} · ${h(g.room)}</small>
      <small>${short(g.next[0].day)}, ${g.next[0].time} · Свободно ${g.free} из ${g.capacity}</small></div>
      ${button("account-details", "Выбрать", "chevron-right", "soft", g.id)}</div>`,
        )
        .join(""),
    true,
  );
}

function groupInfo(group) {
  return `<p>${h(group.teacher)} · ${h(group.room)}<br>${group.times}</p>
  <div class="pair">Осталось занятий <b>${group.remaining}</b></div>
  <div class="pair">Свободные места <b>${group.free} из ${group.capacity}</b></div>`;
}

function agendaPreview(group) {
  return (
    group.next
      .map(
        (item) => `<div class="pair">
     <div class="grow"><b>${date(item.day)} · ${item.time}</b>
     <small>${h(item.topic)} · ${h(item.room)}</small></div></div>`,
      )
      .join("") || empty("Предстоящих занятий нет")
  );
}

function confirmSection(id) {
  const g = available.groups.find((row) => row.id == id);
  modal(
    h(g.title) + " · " + h(g.code),
    groupInfo(g) +
      head("Ближайшие занятия") +
      agendaPreview(g) +
      `<p>Запись займёт одно место в этом семестре. Заявка на следующий семестр оформляется отдельно.</p>
    <div class="actions">${button("account-join", "Записаться", "check", "primary", id)}
    ${button("account-groups", "Другие группы", "arrow-left", "outline", g.course)}</div>`,
  );
}

async function accountClick(action, id) {
  switch (action) {
    case "account-login":
      return renderAccess(false);
    case "account-signup":
      return renderAccess(true);
    case "account-register":
    case "account-out":
      await api("logout");
      history.replaceState(null, "", action === "account-register" ? "/#register" : "/");
      location.reload();
      return;
    case "account-groups":
      return showOpenGroups(id);
    case "account-details":
      return confirmSection(id);
    case "account-exclusions":
      return modal(
        "Условия записи",
        "<p>Учитываем оставшиеся занятия, доступные места, условия допуска и обязательное расписание. Для каждой исключённой группы показана первая причина.</p>" +
          Object.entries(available.excluded)
            .map(([k, n]) => `<div class="pair">${h(k)}<b>${n}</b></div>`)
            .join(""),
      );
    case "account-join": {
      try {
        const result = await api("join-section", { id });
        await reload();
        const next = upcoming(D.lessons).find((item) => item.group == id);
        if (next) week = shift(next.day, -dow(next.day));
        await navigate("calendar", false);
        toast("Вы зачислены · " + result.code);
      } catch (error) {
        $("#dialog").close();
        await reload();
        await navigate("available");
        toast(error.message);
      }
    }
  }
}

document.addEventListener("input", ({ target }) => {
  if (target.id === "openSearch") {
    availableQuery = target.value;
    $("#openResults").innerHTML = availableCards();
  }
});
document.addEventListener("change", ({ target }) => {
  if (target.id === "openCourse" || target.id === "openDay") {
    availableCourse = $("#openCourse").value;
    availableDay = $("#openDay").value;
    $("#openResults").innerHTML = availableCards();
  }
});
