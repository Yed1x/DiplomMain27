-- Сценарии для защиты. Все запросы работают только на чтение.
-- 1. Численность студентов по факультетам и курсам обучения.
SELECT f.title AS faculty, c.year AS study_year, COUNT(*) AS students,
       SUM(CASE WHEN p.adapted THEN 1 ELSE 0 END) AS adapted_count
FROM sport_person p
JOIN sport_cohort c ON c.id = p.cohort_id
JOIN sport_faculty f ON f.id = c.faculty_id
WHERE p.role = 'student'
GROUP BY f.id, f.title, c.year
ORDER BY f.title, c.year;

-- 2. Спрос по первому выбору. Учитываем и группы без заявок.
SELECT c.title, s.code, s.capacity, COUNT(pr.id) AS first_choices,
       COUNT(pr.id) - s.capacity AS demand_minus_places
FROM sport_section s
JOIN sport_course c ON c.id = s.course_id
LEFT JOIN sport_preference pr ON pr.section_id = s.id AND pr.rank = 1
WHERE s.term_id = (SELECT id FROM sport_term ORDER BY start DESC LIMIT 1)
  AND s.opened
GROUP BY c.title, s.id, s.code, s.capacity
ORDER BY demand_minus_places DESC, s.code;

-- 3. Группы и посещаемость. Опоздание засчитывается как посещение.
SELECT s.code, c.title, COUNT(a.id) AS marks,
       ROUND(100.0 * SUM(CASE WHEN a.status IN ('present','late') THEN 1 ELSE 0 END)
             / NULLIF(COUNT(a.id),0), 1) AS attendance_percent
FROM sport_attendance a
JOIN sport_lesson l ON l.id = a.lesson_id
JOIN sport_section s ON s.id = l.section_id
JOIN sport_course c ON c.id = s.course_id
WHERE NOT l.cancelled
GROUP BY s.id,s.code,c.title
ORDER BY attendance_percent DESC, s.code;

-- 4. Динамика результатов по упражнениям одного студента.
SELECT p.number, st.name, l.day, r.value, st.unit,
       r.value - LAG(r.value) OVER (
           PARTITION BY r.student_id, r.standard_id ORDER BY l.day, l.pair, r.id
       ) AS delta,
       CASE WHEN (st.higher AND r.value >= st.target)
              OR (NOT st.higher AND r.value <= st.target)
            THEN 'Выполнено' ELSE 'В процессе' END AS goal
FROM sport_result r
JOIN sport_person p ON p.id = r.student_id
JOIN sport_standard st ON st.id = r.standard_id
JOIN sport_lesson l ON l.id = r.lesson_id
WHERE p.number = 'S100001'
ORDER BY st.name, l.day;

-- 5. Причина ручного разбора после публикации. До публикации выборка пустая.
SELECT p.number, p.name, t.title, COUNT(pr.id) AS preferences
FROM sport_application a
JOIN sport_term t ON t.id = a.term_id
JOIN sport_person p ON p.id = a.student_id
LEFT JOIN sport_enrollment e ON e.student_id = a.student_id AND e.term_id = a.term_id
LEFT JOIN sport_preference pr ON pr.application_id = a.id
WHERE t.published AND e.id IS NULL
GROUP BY p.id,p.number,p.name,t.title
ORDER BY preferences,p.number;

-- 6. Проверка целостности. В корректной базе превышений вместимости нет.
SELECT s.code, t.title, s.capacity, COUNT(e.id) AS enrolled
FROM sport_section s
JOIN sport_term t ON t.id = s.term_id
LEFT JOIN sport_enrollment e ON e.section_id = s.id
GROUP BY s.id,s.code,t.title,s.capacity
HAVING COUNT(e.id) > s.capacity;

-- 7. Конфликты расписания преподавателя. Ожидается пустой набор.
SELECT s.teacher_id, l.day, l.pair, COUNT(*) AS conflicts
FROM sport_lesson l
JOIN sport_section s ON s.id = l.section_id
WHERE NOT l.cancelled
GROUP BY s.teacher_id,l.day,l.pair
HAVING COUNT(*) > 1;
