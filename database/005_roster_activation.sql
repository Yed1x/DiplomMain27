BEGIN;
--
-- Add field activation_hash to person
--
CREATE TABLE "new__sport_person" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "activation_hash" varchar(64) NOT NULL, "role" varchar(12) NOT NULL, "name" varchar(120) NOT NULL, "number" varchar(20) NOT NULL UNIQUE, "adapted" bool NOT NULL, "account_id" integer NULL UNIQUE REFERENCES "auth_user" ("id") DEFERRABLE INITIALLY DEFERRED, "cohort_id" bigint NULL REFERENCES "sport_cohort" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__sport_person" ("id", "role", "name", "number", "adapted", "account_id", "cohort_id", "activation_hash") SELECT "id", "role", "name", "number", "adapted", "account_id", "cohort_id", '' FROM "sport_person";
DROP TABLE "sport_person";
ALTER TABLE "new__sport_person" RENAME TO "sport_person";
CREATE INDEX "sport_person_name_a0b89b12" ON "sport_person" ("name");
CREATE INDEX "sport_person_cohort_id_5f3c6751" ON "sport_person" ("cohort_id");
--
-- Add field activation_until to person
--
ALTER TABLE "sport_person" ADD COLUMN "activation_until" datetime NULL;
COMMIT;
