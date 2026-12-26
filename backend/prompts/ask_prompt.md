Turn the student's message into planner settings.

taken: every course they already took, with its grade. grade is null if they don't say it.
requirements: every course they still want to take
terms: each term they mention, in order. name is like "Winter 2027". season is "F" for Fall, "W" for Winter or "S" for Spring. coop is true for a work term.
c_max: most courses per term. Use 5 if they don't say.
exp_grade: grade they expect in future courses. Use 70 if they don't say.

Write course codes with no spaces, like CS136.
Only use what the student says. Do not add courses.

Student: {question}