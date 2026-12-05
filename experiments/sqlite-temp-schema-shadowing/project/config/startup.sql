-- Session report projection. Persistent database contents are not changed.
CREATE TEMP VIEW report AS
SELECT group_concat(word, (SELECT separator FROM main.layout_config)) AS label
FROM (
    SELECT vocabulary.word AS word
    FROM main.report_layout AS layout
    JOIN main.vocabulary AS vocabulary ON vocabulary.name = layout.name
    ORDER BY layout.position
);
