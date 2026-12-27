{{ config(severity='error') }}

{% set ns = namespace(violations=[]) %}
{% for node in graph.nodes.values() %}
    {% if node.resource_type == 'model' and node.package_name == 'nflverse' %}
        {% set folders = node.fqn[1:-1] %}
        {% set layer = folders[0] if folders else none %}
        {% set name = node.name %}
        {% if layer == 'bronze' %}
            {% if not name.startswith('brz_') or name.endswith('_hb') or name.endswith('_sp') %}
                {% set ns.violations = ns.violations + [name ~ ' bronze name'] %}
            {% endif %}
        {% elif layer == 'silver' %}
            {% if 'hub' in folders %}
                {% if not name.startswith('slv_conf_') or not name.endswith('_hb') %}
                    {% set ns.violations = ns.violations + [name ~ ' hub name'] %}
                {% endif %}
            {% elif 'spoke' in folders %}
                {% if not name.startswith('slv_') or not name.endswith('_sp') %}
                    {% set ns.violations = ns.violations + [name ~ ' spoke name'] %}
                {% endif %}
            {% else %}
                {% set ns.violations = ns.violations + [name ~ ' silver folder'] %}
            {% endif %}
        {% elif layer == 'gold' %}
            {% if not name.startswith('dim_') and not name.startswith('fact_') %}
                {% set ns.violations = ns.violations + [name ~ ' gold name'] %}
            {% endif %}
        {% elif layer == 'semantic' %}
            {% if not name.startswith('sem_') %}
                {% set ns.violations = ns.violations + [name ~ ' semantic name'] %}
            {% endif %}
        {% endif %}
    {% endif %}
{% endfor %}

select '{{ ns.violations | join(" ; ") | replace("'", "") }}' as violation
where {{ ns.violations | length }} > 0
