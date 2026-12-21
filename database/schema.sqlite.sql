BEGIN;
--
-- Create model Course
--
CREATE TABLE "sport_course" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "title" varchar(80) NOT NULL UNIQUE, "description" text NOT NULL, "icon" varchar(32) NOT NULL, "adaptive" bool NOT NULL, "level" varchar(32) NOT NULL);
--
-- Create model Faculty
--
CREATE TABLE "sport_faculty" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "title" varchar(100) NOT NULL UNIQUE);
--
-- Create model Room
--
CREATE TABLE "sport_room" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "name" varchar(100) NOT NULL UNIQUE, "capacity" smallint unsigned NOT NULL CHECK ("capacity" >= 0));
--
-- Create model Standard
--
CREATE TABLE "sport_standard" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "name" varchar(80) NOT NULL, "unit" varchar(16) NOT NULL, "target" real NOT NULL, "higher" bool NOT NULL);
--
-- Create model Term
--
CREATE TABLE "sport_term" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "title" varchar(60) NOT NULL UNIQUE, "start" date NOT NULL, "deadline" date NOT NULL, "seed" integer unsigned NOT NULL CHECK ("seed" >= 0), "published" bool NOT NULL);
--
-- Create model Cohort
--
CREATE TABLE "sport_cohort" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "code" varchar(20) NOT NULL UNIQUE, "year" smallint unsigned NOT NULL CHECK ("year" >= 0), "faculty_id" bigint NOT NULL REFERENCES "sport_faculty" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Person
--
CREATE TABLE "sport_person" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "role" varchar(12) NOT NULL, "name" varchar(120) NOT NULL, "number" varchar(20) NOT NULL UNIQUE, "adapted" bool NOT NULL, "account_id" integer NULL UNIQUE REFERENCES "auth_user" ("id") DEFERRABLE INITIALLY DEFERRED, "cohort_id" bigint NULL REFERENCES "sport_cohort" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Message
--
CREATE TABLE "sport_message" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "title" varchar(100) NOT NULL, "body" text NOT NULL, "created" datetime NOT NULL, "read" bool NOT NULL, "recipient_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "sender_id" bigint NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Audit
--
CREATE TABLE "sport_audit" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "action" varchar(100) NOT NULL, "detail" text NOT NULL, "created" datetime NOT NULL, "actor_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Application
--
CREATE TABLE "sport_application" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "submitted" datetime NOT NULL, "student_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "term_id" bigint NOT NULL REFERENCES "sport_term" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Section
--
CREATE TABLE "sport_section" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "code" varchar(24) NOT NULL, "capacity" smallint unsigned NOT NULL CHECK ("capacity" >= 0), "slots" text NOT NULL CHECK ((JSON_VALID("slots") OR "slots" IS NULL)), "opened" bool NOT NULL, "course_id" bigint NOT NULL REFERENCES "sport_course" ("id") DEFERRABLE INITIALLY DEFERRED, "room_id" bigint NOT NULL REFERENCES "sport_room" ("id") DEFERRABLE INITIALLY DEFERRED, "teacher_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "term_id" bigint NOT NULL REFERENCES "sport_term" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Lesson
--
CREATE TABLE "sport_lesson" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "day" date NOT NULL, "pair" smallint unsigned NOT NULL CHECK ("pair" >= 0), "topic" varchar(120) NOT NULL, "cancelled" bool NOT NULL, "room_id" bigint NOT NULL REFERENCES "sport_room" ("id") DEFERRABLE INITIALLY DEFERRED, "section_id" bigint NOT NULL REFERENCES "sport_section" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Result
--
CREATE TABLE "sport_result" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "value" real NOT NULL, "lesson_id" bigint NOT NULL REFERENCES "sport_lesson" ("id") DEFERRABLE INITIALLY DEFERRED, "student_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "standard_id" bigint NOT NULL REFERENCES "sport_standard" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Run
--
CREATE TABLE "sport_run" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created" datetime NOT NULL, "snapshot" text NOT NULL CHECK ((JSON_VALID("snapshot") OR "snapshot" IS NULL)), "matches" text NOT NULL CHECK ((JSON_VALID("matches") OR "matches" IS NULL)), "stats" text NOT NULL CHECK ((JSON_VALID("stats") OR "stats" IS NULL)), "published" bool NOT NULL, "term_id" bigint NOT NULL REFERENCES "sport_term" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Enrollment
--
CREATE TABLE "sport_enrollment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "student_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "section_id" bigint NOT NULL REFERENCES "sport_section" ("id") DEFERRABLE INITIALLY DEFERRED, "term_id" bigint NOT NULL REFERENCES "sport_term" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Block
--
CREATE TABLE "sport_block" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "slot" smallint unsigned NOT NULL CHECK ("slot" >= 0), "cohort_id" bigint NOT NULL REFERENCES "sport_cohort" ("id") DEFERRABLE INITIALLY DEFERRED, "term_id" bigint NOT NULL REFERENCES "sport_term" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Attendance
--
CREATE TABLE "sport_attendance" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "status" varchar(8) NOT NULL, "lesson_id" bigint NOT NULL REFERENCES "sport_lesson" ("id") DEFERRABLE INITIALLY DEFERRED, "student_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "valid_mark" CHECK ("status" IN ('present', 'late', 'absent', 'excused')));
--
-- Create model Preference
--
CREATE TABLE "sport_preference" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "rank" smallint unsigned NOT NULL CHECK ("rank" >= 0), "application_id" bigint NOT NULL REFERENCES "sport_application" ("id") DEFERRABLE INITIALLY DEFERRED, "section_id" bigint NOT NULL REFERENCES "sport_section" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "valid_rank" CHECK ("rank" BETWEEN 1 AND 3));
--
-- Create index sport_lesso_section_426efb_idx on field(s) section, day of model lesson
--
CREATE INDEX "sport_lesso_section_426efb_idx" ON "sport_lesson" ("section_id", "day");
--
-- Create constraint unique_room_booking on model lesson
--
CREATE UNIQUE INDEX "unique_room_booking" ON "sport_lesson" ("day", "pair", "room_id") WHERE NOT "cancelled";
--
-- Alter unique_together for result (1 constraint(s))
--
CREATE UNIQUE INDEX "sport_result_student_id_lesson_id_standard_id_10832fbe_uniq" ON "sport_result" ("student_id", "lesson_id", "standard_id");
--
-- Create constraint positive_limit on model section
--
CREATE TABLE "new__sport_section" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "code" varchar(24) NOT NULL, "capacity" smallint unsigned NOT NULL CHECK ("capacity" >= 0), "slots" text NOT NULL CHECK ((JSON_VALID("slots") OR "slots" IS NULL)), "opened" bool NOT NULL, "course_id" bigint NOT NULL REFERENCES "sport_course" ("id") DEFERRABLE INITIALLY DEFERRED, "room_id" bigint NOT NULL REFERENCES "sport_room" ("id") DEFERRABLE INITIALLY DEFERRED, "teacher_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "term_id" bigint NOT NULL REFERENCES "sport_term" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "positive_limit" CHECK ("capacity" >= 1));
INSERT INTO "new__sport_section" ("id", "code", "capacity", "slots", "opened", "course_id", "room_id", "teacher_id", "term_id") SELECT "id", "code", "capacity", "slots", "opened", "course_id", "room_id", "teacher_id", "term_id" FROM "sport_section";
DROP TABLE "sport_section";
ALTER TABLE "new__sport_section" RENAME TO "sport_section";
CREATE INDEX "sport_cohort_faculty_id_d8b1a839" ON "sport_cohort" ("faculty_id");
CREATE INDEX "sport_person_name_a0b89b12" ON "sport_person" ("name");
CREATE INDEX "sport_person_cohort_id_5f3c6751" ON "sport_person" ("cohort_id");
CREATE INDEX "sport_message_recipient_id_61812deb" ON "sport_message" ("recipient_id");
CREATE INDEX "sport_message_sender_id_c86a2a78" ON "sport_message" ("sender_id");
CREATE INDEX "sport_audit_actor_id_932deed1" ON "sport_audit" ("actor_id");
CREATE INDEX "sport_application_student_id_20b26689" ON "sport_application" ("student_id");
CREATE INDEX "sport_application_term_id_2e2b31e8" ON "sport_application" ("term_id");
CREATE INDEX "sport_lesson_day_ebac98d7" ON "sport_lesson" ("day");
CREATE INDEX "sport_lesson_room_id_f303b2ac" ON "sport_lesson" ("room_id");
CREATE INDEX "sport_lesson_section_id_c06ff623" ON "sport_lesson" ("section_id");
CREATE INDEX "sport_result_lesson_id_d42e21e3" ON "sport_result" ("lesson_id");
CREATE INDEX "sport_result_student_id_346127ea" ON "sport_result" ("student_id");
CREATE INDEX "sport_result_standard_id_bc384594" ON "sport_result" ("standard_id");
CREATE INDEX "sport_run_term_id_bb4e9802" ON "sport_run" ("term_id");
CREATE INDEX "sport_enrollment_student_id_286dac29" ON "sport_enrollment" ("student_id");
CREATE INDEX "sport_enrollment_section_id_87302589" ON "sport_enrollment" ("section_id");
CREATE INDEX "sport_enrollment_term_id_345da8df" ON "sport_enrollment" ("term_id");
CREATE INDEX "sport_block_cohort_id_75024d6b" ON "sport_block" ("cohort_id");
CREATE INDEX "sport_block_term_id_0dbc920c" ON "sport_block" ("term_id");
CREATE UNIQUE INDEX "sport_attendance_lesson_id_student_id_857d7973_uniq" ON "sport_attendance" ("lesson_id", "student_id");
CREATE INDEX "sport_attendance_lesson_id_a8780375" ON "sport_attendance" ("lesson_id");
CREATE INDEX "sport_attendance_student_id_7360f708" ON "sport_attendance" ("student_id");
CREATE UNIQUE INDEX "sport_preference_application_id_section_id_bd07ea43_uniq" ON "sport_preference" ("application_id", "section_id");
CREATE UNIQUE INDEX "sport_preference_application_id_rank_ca4ba02d_uniq" ON "sport_preference" ("application_id", "rank");
CREATE INDEX "sport_preference_application_id_109d7e25" ON "sport_preference" ("application_id");
CREATE INDEX "sport_preference_section_id_1b0d28fb" ON "sport_preference" ("section_id");
CREATE INDEX "sport_section_course_id_1a8f861d" ON "sport_section" ("course_id");
CREATE INDEX "sport_section_room_id_8595a607" ON "sport_section" ("room_id");
CREATE INDEX "sport_section_teacher_id_ba740283" ON "sport_section" ("teacher_id");
CREATE INDEX "sport_section_term_id_64f06751" ON "sport_section" ("term_id");
--
-- Alter unique_together for section (1 constraint(s))
--
CREATE UNIQUE INDEX "sport_section_term_id_code_ddc842d6_uniq" ON "sport_section" ("term_id", "code");
--
-- Alter unique_together for enrollment (1 constraint(s))
--
CREATE UNIQUE INDEX "sport_enrollment_student_id_term_id_8e54e2bf_uniq" ON "sport_enrollment" ("student_id", "term_id");
--
-- Alter unique_together for block (1 constraint(s))
--
CREATE UNIQUE INDEX "sport_block_term_id_cohort_id_slot_4a2bc2e7_uniq" ON "sport_block" ("term_id", "cohort_id", "slot");
--
-- Alter unique_together for application (1 constraint(s))
--
CREATE UNIQUE INDEX "sport_application_student_id_term_id_5bff85cf_uniq" ON "sport_application" ("student_id", "term_id");
COMMIT;
