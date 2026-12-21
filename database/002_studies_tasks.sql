BEGIN;
--
-- Create model Experiment
--
CREATE TABLE "sport_experiment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "name" varchar(100) NOT NULL, "created" datetime NOT NULL, "inputs" text NOT NULL CHECK ((JSON_VALID("inputs") OR "inputs" IS NULL)), "report" text NOT NULL CHECK ((JSON_VALID("report") OR "report" IS NULL)), "owner_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "term_id" bigint NOT NULL REFERENCES "sport_term" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model StudyTask
--
CREATE TABLE "sport_studytask" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "title" varchar(120) NOT NULL, "body" text NOT NULL, "deadline" date NOT NULL, "created" datetime NOT NULL, "updated" datetime NOT NULL, "state" varchar(16) NOT NULL, "version" integer unsigned NOT NULL CHECK ("version" >= 0), "author_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "lesson_id" bigint NULL REFERENCES "sport_lesson" ("id") DEFERRABLE INITIALLY DEFERRED, "section_id" bigint NOT NULL REFERENCES "sport_section" ("id") DEFERRABLE INITIALLY DEFERRED, "student_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model TaskEvent
--
CREATE TABLE "sport_taskevent" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "version" integer unsigned NOT NULL CHECK ("version" >= 0), "action" varchar(24) NOT NULL, "text" text NOT NULL, "created" datetime NOT NULL, "actor_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "task_id" bigint NOT NULL REFERENCES "sport_studytask" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create index sport_study_student_6ee06d_idx on field(s) student, state, deadline of model studytask
--
CREATE INDEX "sport_study_student_6ee06d_idx" ON "sport_studytask" ("student_id", "state", "deadline");
--
-- Create index sport_study_section_527924_idx on field(s) section, state of model studytask
--
CREATE INDEX "sport_study_section_527924_idx" ON "sport_studytask" ("section_id", "state");
--
-- Create constraint one_active_followup on model studytask
--
CREATE UNIQUE INDEX "one_active_followup" ON "sport_studytask" ("student_id", "lesson_id") WHERE "state" IN ('open', 'submitted', 'revise');
--
-- Create constraint task_state_valid on model studytask
--
CREATE TABLE "new__sport_studytask" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "title" varchar(120) NOT NULL, "body" text NOT NULL, "deadline" date NOT NULL, "created" datetime NOT NULL, "updated" datetime NOT NULL, "state" varchar(16) NOT NULL, "version" integer unsigned NOT NULL CHECK ("version" >= 0), "author_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "lesson_id" bigint NULL REFERENCES "sport_lesson" ("id") DEFERRABLE INITIALLY DEFERRED, "section_id" bigint NOT NULL REFERENCES "sport_section" ("id") DEFERRABLE INITIALLY DEFERRED, "student_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "task_state_valid" CHECK ("state" IN ('open', 'submitted', 'revise', 'done', 'cancelled')));
INSERT INTO "new__sport_studytask" ("id", "title", "body", "deadline", "created", "updated", "state", "version", "author_id", "lesson_id", "section_id", "student_id") SELECT "id", "title", "body", "deadline", "created", "updated", "state", "version", "author_id", "lesson_id", "section_id", "student_id" FROM "sport_studytask";
DROP TABLE "sport_studytask";
ALTER TABLE "new__sport_studytask" RENAME TO "sport_studytask";
CREATE INDEX "sport_experiment_owner_id_74cec48a" ON "sport_experiment" ("owner_id");
CREATE INDEX "sport_experiment_term_id_7b08d57c" ON "sport_experiment" ("term_id");
CREATE INDEX "sport_taskevent_actor_id_6a052d94" ON "sport_taskevent" ("actor_id");
CREATE INDEX "sport_taskevent_task_id_6a1074c1" ON "sport_taskevent" ("task_id");
CREATE UNIQUE INDEX "one_active_followup" ON "sport_studytask" ("student_id", "lesson_id") WHERE "state" IN ('open', 'submitted', 'revise');
CREATE INDEX "sport_studytask_author_id_5d32155b" ON "sport_studytask" ("author_id");
CREATE INDEX "sport_studytask_lesson_id_a72c928c" ON "sport_studytask" ("lesson_id");
CREATE INDEX "sport_studytask_section_id_d16a1250" ON "sport_studytask" ("section_id");
CREATE INDEX "sport_studytask_student_id_e1a51fa7" ON "sport_studytask" ("student_id");
CREATE INDEX "sport_study_student_6ee06d_idx" ON "sport_studytask" ("student_id", "state", "deadline");
CREATE INDEX "sport_study_section_527924_idx" ON "sport_studytask" ("section_id", "state");
--
-- Alter unique_together for taskevent (1 constraint(s))
--
CREATE UNIQUE INDEX "sport_taskevent_task_id_version_9cc3034f_uniq" ON "sport_taskevent" ("task_id", "version");
COMMIT;
