# Bounded drains must check their final state

When a drain can clear its last candidate in the last allowed round, use the post-round snapshot for the verdict. Hitting the cap alone does not establish failure.
SDK #336 reproduced all 25 retires completing before a false error; tests at 24, 25 and 26 distinguish success from real overflow.
