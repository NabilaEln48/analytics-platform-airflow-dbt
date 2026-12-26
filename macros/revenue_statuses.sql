{# Order statuses that count as recognised revenue, platform-wide.
   Keep in step with REVENUE_STATUSES in app/db.py. #}
{% macro revenue_statuses() %}
    ('paid', 'shipped', 'delivered')
{% endmacro %}
