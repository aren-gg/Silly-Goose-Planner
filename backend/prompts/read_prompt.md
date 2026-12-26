Pull the student's answers out of their message.

year: the year they want to graduate, like 2030. null if they don't say it.
taken: every course they already took, with its grade. grade is null if they don't say it.
spec: the specialization they want, as one of these words: {specs}. "none" if they say they don't want one. null if they don't say.
coop: true if they are in co-op, false if they are not. null if they don't say.

sequence: their co-op sequence, 1, 2, 3 or 4. null if they don't say it.

Write course codes with no spaces, like CS136.
Only use what the student says. Do not guess.

Student: {question}
