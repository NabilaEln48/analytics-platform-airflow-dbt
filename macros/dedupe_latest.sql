{# Keep only the most recently loaded row per business key.
   Used by every staging model so re-ingested records update in place. #}
{% macro dedupe_latest(relation, key_column) %}
    select * from (
        select *,
               row_number() over (
                   partition by {{ key_column }}
                   order by loaded_at desc
               ) as _rn
        from {{ relation }}
    ) deduped
    where _rn = 1
{% endmacro %}
