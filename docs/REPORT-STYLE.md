# Report section formats

How each part of "Jie Wei Report 2" is written. Read this when you write or edit the report,
not when you write code. Class and method names come from each subsystem's `AGENTS.md`.

- **Section 1.3 to 1.7 (per subsystem):** three numbered parts: 1. Subsystem Overview,
  2. Core Responsibilities and Functionalities, 3. Key Classes and Their Relationships.
- **Section 2 use cases:** UC title, Actor, Normal Scenario (numbered), Exceptional
  Scenario (bullets with a bold name). Use the class names from the subsystem docs in the
  steps.
- **Section 3 E-R tables:** columns Attribute | Type | Key | Description.
- **Section 4 pseudo-code:** one block per method, grouped by class:

```
method_name(param1, param2)
Input: param1 (type), param2 (type)
Output: return type and meaning
Function: one sentence on what the method does.
Pseudo-code:
Connect to database;
...
Close connection;
return result;
```

Call methods of other classes as `ClassName.method(...)` so readers can match them to the
class diagram. A worked example of this format is the Section 4.1 pseudo-code in
`src/smart_bookstore/auth/AGENTS.md`.
