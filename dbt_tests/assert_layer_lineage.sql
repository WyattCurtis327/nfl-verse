{{ config(severity='error') }}

{% set ns = namespace(violations=[]) %}
{% for node in graph.nodes.values() %}
    {% if node.resource_type == 'model' and node.package_name == 'nflverse' %}
        {% set folders = node.fqn[1:-1] %}
        {% set layer = folders[0] if folders else none %}
        {% for dep in node.depends_on.nodes %}
            {% if layer == 'silver_src' and dep.startswith('model.') %}
                {% set ns.violations = ns.violations + [node.name ~ ' silver_src reads model ' ~ dep] %}
            {% endif %}
            {% if layer == 'silver_udm' and dep.startswith('source.') %}
                {% set ns.violations = ns.violations + [node.name ~ ' silver_udm reads source ' ~ dep] %}
            {% endif %}
            {% if layer == 'gold' and not (
                dep.startswith('model.nflverse.slv_')
                or dep.startswith('seed.')
            ) %}
                {% if dep.startswith('model.nflverse.') %}
                    {% set ns.violations = ns.violations + [node.name ~ ' gold reads non-udm ' ~ dep] %}
                {% elif dep.startswith('source.') %}
                    {% set ns.violations = ns.violations + [node.name ~ ' gold reads source ' ~ dep] %}
                {% endif %}
            {% endif %}
            {% if layer == 'semantic' %}
                {% if dep.startswith('source.') %}
                    {% set ns.violations = ns.violations + [node.name ~ ' semantic reads source ' ~ dep] %}
                {% elif dep.startswith('model.nflverse.') %}
                    {% set dep_name = dep.split('.')[-1] %}
                    {% if not (dep_name.startswith('dim_') or dep_name.startswith('fact_')) %}
                        {% set ns.violations = ns.violations + [node.name ~ ' semantic reads non-gold ' ~ dep] %}
                    {% endif %}
                {% endif %}
            {% endif %}
        {% endfor %}
        {% if layer == 'silver_udm' and 'hub' in folders %}
            {% for dep in node.depends_on.nodes %}
                {% if dep.endswith('_sp') %}
                    {% set ns.violations = ns.violations + [node.name ~ ' hub reads spoke ' ~ dep] %}
                {% endif %}
            {% endfor %}
        {% endif %}
        {% if layer == 'silver_udm' and 'ref' in node.name %}
            {% for dep in node.depends_on.nodes %}
                {% if dep.startswith('model.nflverse.slv_conf_') and not ('_ref_' in dep or dep.endswith('_xref_hb')) %}
                    {% if dep.endswith('_hb') and '_ref_' not in dep %}
                        {% set ns.violations = ns.violations + [node.name ~ ' reference hub reads entity hub ' ~ dep] %}
                    {% endif %}
                {% endif %}
            {% endfor %}
        {% endif %}
    {% endif %}
{% endfor %}

select '{{ ns.violations | join(" ; ") | replace("'", "") }}' as violation
where {{ ns.violations | length }} > 0
