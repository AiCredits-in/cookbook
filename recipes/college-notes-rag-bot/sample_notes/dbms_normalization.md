# DBMS: Normalization

Normalization is the process of organising a relational database to reduce data redundancy and avoid update, insert and delete anomalies. It works by decomposing a large table into smaller, well-structured tables linked by keys.

First Normal Form (1NF): every column holds atomic values and there are no repeating groups. A column that stores a list such as "Maths, Physics" violates 1NF.

Second Normal Form (2NF): the table is in 1NF and every non-key attribute depends on the whole primary key. This matters only when the primary key is composite. A partial dependency, where an attribute depends on just part of the key, must be removed.

Third Normal Form (3NF): the table is in 2NF and there is no transitive dependency, meaning a non-key attribute must not depend on another non-key attribute. For example, if StudentID determines CourseID and CourseID determines CourseName, then CourseName should live in a separate Course table.

Boyce-Codd Normal Form (BCNF): a stricter version of 3NF. For every functional dependency X -> Y, X must be a super key. BCNF removes the remaining anomalies that can survive in 3NF when a table has overlapping candidate keys.

Higher normalization is not always better. Joining many small tables can slow down read-heavy queries, so some systems denormalize on purpose for speed.
