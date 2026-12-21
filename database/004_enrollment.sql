BEGIN;
--
-- Add field first_pair to enrollment
--
CREATE TABLE "new__sport_enrollment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "first_pair" smallint unsigned NOT NULL CHECK ("first_pair" >= 0), "student_id" bigint NOT NULL REFERENCES "sport_person" ("id") DEFERRABLE INITIALLY DEFERRED, "section_id" bigint NOT NULL REFERENCES "sport_section" ("id") DEFERRABLE INITIALLY DEFERRED, "term_id" bigint NOT NULL REFERENCES "sport_term" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__sport_enrollment" ("id", "student_id", "section_id", "term_id", "first_pair") SELECT "id", "student_id", "section_id", "term_id", 0 FROM "sport_enrollment";
DROP TABLE "sport_enrollment";
ALTER TABLE "new__sport_enrollment" RENAME TO "sport_enrollment";
CREATE UNIQUE INDEX "sport_enrollment_student_id_term_id_8e54e2bf_uniq" ON "sport_enrollment" ("student_id", "term_id");
CREATE INDEX "sport_enrollment_student_id_286dac29" ON "sport_enrollment" ("student_id");
CREATE INDEX "sport_enrollment_section_id_87302589" ON "sport_enrollment" ("section_id");
CREATE INDEX "sport_enrollment_term_id_345da8df" ON "sport_enrollment" ("term_id");
--
-- Add field starts_on to enrollment
--
ALTER TABLE "sport_enrollment" ADD COLUMN "starts_on" date NULL;
COMMIT;
