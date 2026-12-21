BEGIN;
--
-- Create model PlannerProfile
--
CREATE TABLE "sport_plannerprofile" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "updated" datetime NOT NULL, "preferences" text NOT NULL CHECK ((JSON_VALID("preferences") OR "preferences" IS NULL)), "student_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "term_id" bigint NOT NULL REFERENCES "sport_term" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE UNIQUE INDEX "sport_plannerprofile_student_id_term_id_711a68bf_uniq" ON "sport_plannerprofile" ("student_id", "term_id");
CREATE INDEX "sport_plannerprofile_student_id_1aa61d82" ON "sport_plannerprofile" ("student_id");
CREATE INDEX "sport_plannerprofile_term_id_03460349" ON "sport_plannerprofile" ("term_id");
COMMIT;
