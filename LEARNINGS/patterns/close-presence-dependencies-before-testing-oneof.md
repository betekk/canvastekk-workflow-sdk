# Close presence dependencies before testing `oneOf`

- For START rules built from required groups and `dependentRequired`, seed one group from each choice keyword plus mandatory filled inputs, then follow every dependency. If that smallest set already matches multiple `oneOf` groups, adding values cannot repair it.
- Use this to lint impossible alternatives without enumerating all input sets. In #366 the result matched an exhaustive value-set check across 2,000 generated cases; missing and null were treated as empty before evaluating groups.
