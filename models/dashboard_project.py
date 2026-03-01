from collections import defaultdict
from datetime import datetime, timedelta

from markupsafe import escape

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProjectManagerDashboard(models.TransientModel):
    _name = "project.manager.dashboard"
    _description = "Project Manager Dashboard"
    _rec_name = "name"

    name = fields.Char(default="Dashboard")
    period_filter = fields.Selection(
        [
            ("this_month", "This Month"),
            ("last_month", "Last Month"),
            ("this_year", "This Year"),
            ("last_7_days", "Last 7 Days"),
            ("last_30_days", "Last 30 Days"),
            ("custom_range", "Custom Range"),
        ],
        compute="_compute_period_fields",
        inverse="_inverse_period_fields",
        required=True,
        string="Period",
    )
    date_from = fields.Date(compute="_compute_period_fields", inverse="_inverse_period_fields", string="Date From")
    date_to = fields.Date(compute="_compute_period_fields", inverse="_inverse_period_fields", string="Date To")

    # KPI fields
    project_count = fields.Integer(compute="_compute_kpis", string="Active Projects")
    task_count = fields.Integer(compute="_compute_kpis", string="Tasks")
    task_done_count = fields.Integer(compute="_compute_kpis", string="Tasks Done")
    task_overdue_count = fields.Integer(compute="_compute_kpis", string="Overdue")
    task_due_7_days_count = fields.Integer(compute="_compute_kpis", string="Due 7 Days")
    project_completion = fields.Float(compute="_compute_kpis", string="Completion %")
    task_cancelled_count = fields.Integer(compute="_compute_kpis", string="Tasks Cancelled")
    completion_chart_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="Project Completion Chart",
    )
    task_status_diagram_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="Task Status Diagram",
    )
    trend_30d_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="30 Days Trend",
    )
    workload_assignee_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="Workload by Assignee",
    )
    overdue_aging_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="Overdue Aging",
    )
    deadline_14d_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="Upcoming Deadline 14 Days",
    )
    bottleneck_stage_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="Bottleneck by Stage",
    )
    top_risk_projects_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="Top Projects at Risk",
    )
    on_time_delivery_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="On-Time Delivery Rate",
    )
    kpi_cards_html = fields.Html(
        compute="_compute_visualizations",
        sanitize=False,
        string="KPI Cards",
    )

    def init(self):
        table = self._table
        self._cr.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS period_filter varchar")
        self._cr.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS date_from date")
        self._cr.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS date_to date")
        self._cr.execute(
            f"UPDATE {table} SET period_filter = 'this_month' WHERE period_filter IS NULL"
        )

    def name_get(self):
        return [(rec.id, "Dashboard") for rec in self]

    def _default_date_from(self):
        today = fields.Date.context_today(self)
        return today.replace(day=1)

    def _default_date_to(self):
        today = fields.Date.context_today(self)
        month_first = today.replace(day=1)
        next_month = (month_first + timedelta(days=32)).replace(day=1)
        return next_month - timedelta(days=1)

    def _period_param_key(self, name):
        return f"dashboard_project.{name}.uid_{self.env.uid}"

    @api.depends_context("uid")
    def _compute_period_fields(self):
        icp = self.env["ir.config_parameter"].sudo()
        for rec in self:
            period_value = icp.get_param(rec._period_param_key("period_filter")) or "this_month"
            if period_value not in {
                "this_month",
                "last_month",
                "this_year",
                "last_7_days",
                "last_30_days",
                "custom_range",
            }:
                period_value = "this_month"

            stored_from = fields.Date.to_date(icp.get_param(rec._period_param_key("date_from")))
            stored_to = fields.Date.to_date(icp.get_param(rec._period_param_key("date_to")))

            rec.period_filter = period_value
            rec.date_from = stored_from
            rec.date_to = stored_to

            start_date, end_date = rec._get_date_range()
            rec.date_from = start_date
            rec.date_to = end_date

    def _inverse_period_fields(self):
        icp = self.env["ir.config_parameter"].sudo()
        for rec in self:
            period_value = rec.period_filter or "this_month"
            icp.set_param(rec._period_param_key("period_filter"), period_value)

            start_date, end_date = rec._get_date_range()
            icp.set_param(rec._period_param_key("date_from"), fields.Date.to_string(start_date))
            icp.set_param(rec._period_param_key("date_to"), fields.Date.to_string(end_date))

    @api.onchange("period_filter")
    def _onchange_period_filter(self):
        for rec in self:
            if rec.period_filter == "custom_range":
                rec.date_from = rec.date_from or rec._default_date_from()
                rec.date_to = rec.date_to or fields.Date.context_today(rec)
                continue

            start_date, end_date = rec._get_date_range()
            rec.date_from = start_date
            rec.date_to = end_date

    @api.constrains("period_filter", "date_from", "date_to")
    def _check_custom_date_range(self):
        for rec in self:
            if rec.period_filter == "custom_range" and rec.date_from and rec.date_to and rec.date_from > rec.date_to:
                raise ValidationError("Custom Range: Date From tidak boleh lebih besar dari Date To.")

    def _get_date_range(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        period = self.period_filter or "this_month"

        if period == "this_month":
            start_date = today.replace(day=1)
            next_month = (start_date + timedelta(days=32)).replace(day=1)
            end_date = next_month - timedelta(days=1)
        elif period == "last_month":
            this_month_start = today.replace(day=1)
            end_date = this_month_start - timedelta(days=1)
            start_date = end_date.replace(day=1)
        elif period == "this_year":
            start_date = today.replace(month=1, day=1)
            end_date = today.replace(month=12, day=31)
        elif period == "last_7_days":
            start_date = today - timedelta(days=6)
            end_date = today
        elif period == "last_30_days":
            start_date = today - timedelta(days=29)
            end_date = today
        else:
            start_date = self.date_from or self._default_date_from()
            end_date = self.date_to or fields.Date.context_today(self)

        if start_date > end_date:
            start_date, end_date = end_date, start_date
        return start_date, end_date

    def _get_datetime_bounds(self, start_date, end_date):
        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.max.time())
        return fields.Datetime.to_string(start_dt), fields.Datetime.to_string(end_dt)

    def _get_reference_date(self, start_date, end_date, today):
        if end_date < today:
            return end_date
        if start_date > today:
            return start_date
        return today

    def _add_datetime_range(self, domain, start_dt, end_dt, field_name="create_date"):
        return list(domain) + [
            (field_name, ">=", start_dt),
            (field_name, "<=", end_dt),
        ]

    def _add_date_range(self, domain, start_date, end_date, field_name="date_deadline"):
        return list(domain) + [
            (field_name, ">=", start_date),
            (field_name, "<=", end_date),
        ]

    def _get_period_context(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        period_start, period_end = self._get_date_range()
        period_start_dt, period_end_dt = self._get_datetime_bounds(period_start, period_end)
        reference_date = self._get_reference_date(period_start, period_end, today)
        return {
            "start_date": period_start,
            "end_date": period_end,
            "start_dt": period_start_dt,
            "end_dt": period_end_dt,
            "today": today,
            "reference_date": reference_date,
        }

    @api.depends("period_filter", "date_from", "date_to")
    def _compute_kpis(self):
        Project = self.env["project.project"]
        Task = self.env["project.task"]

        PROJECT_CLOSED = ["Done", "Cancelled"]
        TASK_CLOSED = ["Done", "Cancelled"]

        today = fields.Date.context_today(self)
        running_projects_domain = [
            ("active", "=", True),
            ("stage_id.name", "not in", PROJECT_CLOSED),
        ]

        task_operational_domain = [
            ("active", "=", True),
            ("stage_id.name", "not in", TASK_CLOSED),
            ("project_id.active", "=", True),
            ("project_id.stage_id.name", "not in", PROJECT_CLOSED),
        ]

        for rec in self:
            period_start, period_end = rec._get_date_range()
            period_start_dt, period_end_dt = rec._get_datetime_bounds(period_start, period_end)
            reference_date = rec._get_reference_date(period_start, period_end, today)
            reference_plus_7 = min(reference_date + timedelta(days=7), period_end)

            running_projects_period_domain = rec._add_datetime_range(
                running_projects_domain,
                period_start_dt,
                period_end_dt,
                "create_date",
            )
            task_operational_period_domain = rec._add_datetime_range(
                task_operational_domain,
                period_start_dt,
                period_end_dt,
                "create_date",
            )

            # Active Projects (operational)
            rec.project_count = Project.search_count(running_projects_period_domain)

            # Open Tasks (operational)
            rec.task_count = Task.search_count(task_operational_period_domain)

            # Tasks Done (hanya Done, project masih running)
            rec.task_done_count = Task.search_count(rec._add_datetime_range([
                ("active", "=", True),
                ("stage_id.name", "=", "Done"),
                ("project_id.active", "=", True),
                ("project_id.stage_id.name", "not in", PROJECT_CLOSED),
            ], period_start_dt, period_end_dt, "create_date"))

            # Overdue (operational)
            rec.task_overdue_count = Task.search_count(rec._add_date_range(task_operational_period_domain + [
                ("date_deadline", "!=", False),
                ("date_deadline", "<", reference_date),
            ], period_start, period_end))

            # Due 7 Days (operational)
            rec.task_due_7_days_count = Task.search_count(task_operational_period_domain + [
                ("date_deadline", "!=", False),
                ("date_deadline", ">=", reference_date),
                ("date_deadline", "<=", reference_plus_7),
            ])

            rec.task_cancelled_count = Task.search_count(rec._add_datetime_range([
                ("active", "=", True),
                ("stage_id.name", "=", "Cancelled"),
                ("project_id.active", "=", True),
                ("project_id.stage_id.name", "not in", ["Done", "Cancelled"]),
            ], period_start_dt, period_end_dt, "create_date"))


            # Global completion% untuk project running (Done tasks / total tasks)
            running_projects = Project.search(running_projects_period_domain)
            # all_tasks = Task.search([("project_id", "in", running_projects.ids)])
            # total_tasks = len(all_tasks)
            # total_done = len(all_tasks.filtered(lambda t: t.stage_id.name == "Done"))
            total_tasks = Task.search_count(rec._add_datetime_range([
                ("project_id", "in", running_projects.ids),
                ("active", "=", True),
            ], period_start_dt, period_end_dt, "create_date"))
            total_done = Task.search_count(rec._add_datetime_range([
                ("project_id", "in", running_projects.ids),
                ("stage_id.name", "=", "Done"),
                ("active", "=", True),
            ], period_start_dt, period_end_dt, "create_date"))
            rec.project_completion = (total_done / total_tasks * 100.0) if total_tasks else 0.0

    @api.depends("period_filter", "date_from", "date_to")
    def _compute_visualizations(self):
        Project = self.env["project.project"]
        Task = self.env["project.task"]
        today = fields.Date.context_today(self)

        for rec in self:
            period_start, period_end = rec._get_date_range()
            period_start_dt, period_end_dt = rec._get_datetime_bounds(period_start, period_end)
            reference_date = rec._get_reference_date(period_start, period_end, today)

            running_projects = Project.search(rec._add_datetime_range([
                ("active", "=", True),
                ("stage_id.name", "not in", ["Done", "Cancelled"]),
            ], period_start_dt, period_end_dt, "create_date"))
            running_project_ids = running_projects.ids

            rec.kpi_cards_html = rec._build_kpi_cards_html()
            rec.completion_chart_html = rec._build_completion_chart_html(
                running_projects,
                Task,
                period_start_dt,
                period_end_dt,
            )
            rec.task_status_diagram_html = rec._build_task_status_diagram_html(
                Task,
                running_project_ids,
                reference_date,
                period_start,
                period_end,
                period_start_dt,
                period_end_dt,
            )
            rec.trend_30d_html = rec._build_trend_30d_html(
                Task,
                running_project_ids,
                period_start,
                period_end,
                reference_date,
                period_start_dt,
                period_end_dt,
            )
            rec.workload_assignee_html = rec._build_workload_assignee_html(
                Task,
                running_project_ids,
                reference_date,
                period_start_dt,
                period_end_dt,
            )
            rec.overdue_aging_html = rec._build_overdue_aging_html(
                Task,
                running_project_ids,
                reference_date,
                period_start,
                period_end,
                period_start_dt,
                period_end_dt,
            )
            rec.deadline_14d_html = rec._build_deadline_14d_html(
                Task,
                running_project_ids,
                reference_date,
                period_start,
                period_end,
                period_start_dt,
                period_end_dt,
            )
            rec.bottleneck_stage_html = rec._build_bottleneck_stage_html(
                Task,
                running_project_ids,
                reference_date,
                period_start_dt,
                period_end_dt,
            )
            rec.top_risk_projects_html = rec._build_top_risk_projects_html(
                Task,
                running_projects,
                reference_date,
                period_start,
                period_end,
                period_start_dt,
                period_end_dt,
            )
            rec.on_time_delivery_html = rec._build_on_time_delivery_html(
                Task,
                running_project_ids,
                period_start_dt,
                period_end_dt,
            )

    def _empty_panel(self, message):
        return '<div class="o_dashboard_empty">{}</div>'.format(escape(message))

    def _group_count_map(self, grouped_data, group_key):
        count_key = f"{group_key}_count"
        result = {}
        for row in grouped_data:
            group_value = row.get(group_key)
            if group_value:
                result[group_value[0]] = row.get(count_key, row.get("__count", 0))
        return result

    def _to_local_date(self, datetime_value):
        if not datetime_value:
            return None
        dt_value = fields.Datetime.to_datetime(datetime_value)
        if not dt_value:
            return None
        return fields.Datetime.context_timestamp(self, dt_value).date()

    def _to_date_value(self, value):
        if not value:
            return None
        return fields.Date.to_date(value)

    def _normalize_text_key(self, text):
        return " ".join((text or "").split()).casefold()

    def _build_kpi_cards_html(self):
        self.ensure_one()

        cards = [
            ("Projects", int(self.project_count or 0), "o_kpi_projects"),
            ("Overdue", int(self.task_overdue_count or 0), "o_kpi_overdue"),
            ("Due 7D", int(self.task_due_7_days_count or 0), "o_kpi_due"),
            ("Tasks", int(self.task_count or 0), "o_kpi_tasks"),
            ("Done", int(self.task_done_count or 0), "o_kpi_done"),
            ("Completion", "{:.1f}%".format(self.project_completion or 0.0), "o_kpi_completion"),
            ("Cancelled", int(self.task_cancelled_count or 0), "o_kpi_cancelled"),
        ]

        card_html = []
        for label, value, color_class in cards:
            card_html.append(
                """
                <div class="o_project_kpi_card {color_class}">
                    <div class="o_project_kpi_label">{label}</div>
                    <div class="o_project_kpi_value">{value}</div>
                </div>
                """.format(
                    color_class=color_class,
                    label=escape(label),
                    value=escape(str(value)),
                )
            )

        return '<div class="o_project_kpi_grid">{}</div>'.format("".join(card_html))

    def _build_completion_chart_html(self, running_projects, task_model, period_start_dt, period_end_dt):
        if not running_projects:
            return self._empty_panel("Belum ada active project untuk ditampilkan.")

        total_data = task_model.read_group(self._add_datetime_range(
            [("project_id", "in", running_projects.ids), ("active", "=", True)],
            period_start_dt,
            period_end_dt,
            "create_date",
        ),
            ["project_id"],
            ["project_id"],
            lazy=False,
        )
        done_data = task_model.read_group(self._add_datetime_range([
            ("project_id", "in", running_projects.ids),
            ("active", "=", True),
            ("stage_id.name", "=", "Done"),
        ], period_start_dt, period_end_dt, "create_date"),
            ["project_id"],
            ["project_id"],
            lazy=False,
        )

        total_by_project = self._group_count_map(total_data, "project_id")
        done_by_project = self._group_count_map(done_data, "project_id")

        rows = []
        for project in running_projects[:8]:
            total = total_by_project.get(project.id, 0)
            done = done_by_project.get(project.id, 0)
            completion = (done / total * 100.0) if total else 0.0

            rows.append(
                """
                <div class="o_dashboard_bar_row">
                    <div class="o_dashboard_bar_label" title="{name}">{name}</div>
                    <div class="o_dashboard_bar_track">
                        <div class="o_dashboard_bar_fill" style="width:{pct:.2f}%"></div>
                    </div>
                    <div class="o_dashboard_bar_value">{pct:.1f}%</div>
                </div>
                """.format(
                    name=escape(project.display_name),
                    pct=completion,
                )
            )

        extra_note = ""
        if len(running_projects) > 8:
            extra_note = (
                '<div class="o_dashboard_chart_note">'
                "Menampilkan 8 project pertama."
                "</div>"
            )

        return (
            '<div class="o_dashboard_chart_card">'
            '<div class="o_dashboard_chart_title">Completion by Project</div>'
            '<div class="o_dashboard_bar_chart">{rows}</div>'
            "{note}"
            "</div>"
        ).format(rows="".join(rows), note=extra_note)

    def _build_task_status_diagram_html(
        self,
        task_model,
        running_project_ids,
        reference_date,
        period_start,
        period_end,
        period_start_dt,
        period_end_dt,
    ):
        if not running_project_ids:
            return self._empty_panel("Belum ada data task untuk diagram.")

        base_domain = self._add_datetime_range(
            [("active", "=", True), ("project_id", "in", running_project_ids)],
            period_start_dt,
            period_end_dt,
            "create_date",
        )
        open_domain = base_domain + [("stage_id.name", "not in", ["Done", "Cancelled"])]

        done_count = task_model.search_count(base_domain + [("stage_id.name", "=", "Done")])
        cancelled_count = task_model.search_count(base_domain + [("stage_id.name", "=", "Cancelled")])
        overdue_count = task_model.search_count(self._add_date_range(
            open_domain + [("date_deadline", "!=", False), ("date_deadline", "<", reference_date)],
            period_start,
            period_end,
        ))
        open_on_track_count = task_model.search_count(
            open_domain + ["|", ("date_deadline", "=", False), ("date_deadline", ">=", reference_date)]
        )

        slices = [
            ("Done", done_count, "o_dash_done"),
            ("Open", open_on_track_count, "o_dash_open"),
            ("Overdue", overdue_count, "o_dash_overdue"),
            ("Cancelled", cancelled_count, "o_dash_cancelled"),
        ]
        total = sum(item[1] for item in slices)

        if not total:
            return self._empty_panel("Belum ada task untuk dihitung.")

        done_pct = done_count / total * 100.0
        open_pct = open_on_track_count / total * 100.0
        overdue_pct = overdue_count / total * 100.0
        boundary_1 = round(done_pct, 2)
        boundary_2 = round(boundary_1 + open_pct, 2)
        boundary_3 = round(boundary_2 + overdue_pct, 2)

        donut_style = (
            "background: conic-gradient("
            f"var(--o-dash-done) 0% {boundary_1}%, "
            f"var(--o-dash-open) {boundary_1}% {boundary_2}%, "
            f"var(--o-dash-overdue) {boundary_2}% {boundary_3}%, "
            f"var(--o-dash-cancelled) {boundary_3}% 100%);"
        )

        legend_items = []
        for label, count, color_class in slices:
            percent = count / total * 100.0
            legend_items.append(
                """
                <div class="o_dashboard_legend_item">
                    <span class="o_dashboard_legend_dot {color_class}"></span>
                    <span class="o_dashboard_legend_label">{label}</span>
                    <span class="o_dashboard_legend_value">{count} ({percent:.1f}%)</span>
                </div>
                """.format(
                    color_class=color_class,
                    label=escape(label),
                    count=count,
                    percent=percent,
                )
            )

        return (
            '<div class="o_dashboard_chart_card">'
            '<div class="o_dashboard_chart_title">Task Status Distribution</div>'
            '<div class="o_dashboard_donut_wrapper">'
            '<div class="o_dashboard_donut" style="{style}"></div>'
            '<div class="o_dashboard_donut_center">{total}</div>'
            "</div>"
            '<div class="o_dashboard_legend">{legend}</div>'
            "</div>"
        ).format(style=donut_style, total=total, legend="".join(legend_items))

    def _build_trend_30d_html(
        self,
        task_model,
        running_project_ids,
        period_start,
        period_end,
        reference_date,
        period_start_dt,
        period_end_dt,
    ):
        if not running_project_ids:
            return self._empty_panel("Belum ada data trend 30 hari.")

        start_date = max(period_start, reference_date - timedelta(days=29))
        end_date = min(reference_date, period_end)
        start_dt = datetime.combine(start_date, datetime.min.time())
        base_domain = [("active", "=", True), ("project_id", "in", running_project_ids)]

        created_tasks = task_model.search([
            *self._add_datetime_range(base_domain, period_start_dt, period_end_dt, "create_date"),
            ("create_date", ">=", fields.Datetime.to_string(start_dt)),
        ])
        done_tasks = task_model.search([
            *self._add_datetime_range(base_domain, period_start_dt, period_end_dt, "create_date"),
            ("stage_id.name", "=", "Done"),
            ("write_date", "!=", False),
            ("write_date", ">=", fields.Datetime.to_string(start_dt)),
            ("write_date", "<=", fields.Datetime.to_string(datetime.combine(end_date, datetime.max.time()))),
        ])

        created_counts = defaultdict(int)
        done_counts = defaultdict(int)
        for task in created_tasks:
            day = self._to_local_date(task.create_date)
            if day and start_date <= day <= end_date:
                created_counts[day] += 1

        for task in done_tasks:
            day = self._to_local_date(task.write_date)
            if day and start_date <= day <= end_date:
                done_counts[day] += 1

        days = [start_date + timedelta(days=idx) for idx in range((end_date - start_date).days + 1)]
        max_value = max(
            [1] + [created_counts[day] for day in days] + [done_counts[day] for day in days]
        )

        columns = []
        for idx, day in enumerate(days):
            created = created_counts[day]
            done = done_counts[day]
            created_height = (created / max_value) * 100.0
            done_height = (done / max_value) * 100.0
            label = day.strftime("%d/%m") if idx % 5 == 0 or idx == len(days) - 1 else "&nbsp;"
            title = "{} | Created: {} | Done: {}".format(day.strftime("%d %b %Y"), created, done)

            columns.append(
                """
                <div class="o_dashboard_micro_col" title="{title}">
                    <div class="o_dashboard_micro_bars">
                        <span class="o_dashboard_micro_bar_created" style="height:{c_h:.2f}%"></span>
                        <span class="o_dashboard_micro_bar_done" style="height:{d_h:.2f}%"></span>
                    </div>
                    <div class="o_dashboard_micro_label">{label}</div>
                </div>
                """.format(
                    title=escape(title),
                    c_h=created_height,
                    d_h=done_height,
                    label=label,
                )
            )

        return (
            '<div class="o_dashboard_chart_card">'
            '<div class="o_dashboard_micro_legend">'
            '<span><i class="o_legend_dot o_dash_created"></i>Created</span>'
            '<span><i class="o_legend_dot o_dash_done"></i>Done</span>'
            "</div>"
            '<div class="o_dashboard_micro_chart">{cols}</div>'
            '<div class="o_dashboard_chart_note">Total Created: {c_total} | Total Done: {d_total}</div>'
            "</div>"
        ).format(
            cols="".join(columns),
            c_total=sum(created_counts.values()),
            d_total=sum(done_counts.values()),
        )

    def _build_workload_assignee_html(self, task_model, running_project_ids, reference_date, period_start_dt, period_end_dt):
        if not running_project_ids:
            return self._empty_panel("Belum ada data workload assignee.")

        open_tasks = task_model.search(self._add_datetime_range([
            ("active", "=", True),
            ("project_id", "in", running_project_ids),
            ("stage_id.name", "not in", ["Done", "Cancelled"]),
        ], period_start_dt, period_end_dt, "create_date"))
        if not open_tasks:
            return self._empty_panel("Tidak ada open task saat ini.")

        stats = defaultdict(lambda: {"name": "", "open": 0, "overdue": 0})
        for task in open_tasks:
            deadline_date = self._to_date_value(task.date_deadline)
            is_overdue = bool(deadline_date and deadline_date < reference_date)
            if task.user_ids:
                for user in task.user_ids:
                    stat = stats[user.id]
                    stat["name"] = user.display_name
                    stat["open"] += 1
                    if is_overdue:
                        stat["overdue"] += 1
            else:
                stat = stats[0]
                stat["name"] = "Unassigned"
                stat["open"] += 1
                if is_overdue:
                    stat["overdue"] += 1

        sorted_stats = sorted(stats.values(), key=lambda item: (item["open"], item["overdue"]), reverse=True)
        visible_stats = sorted_stats[:10]
        max_open = max([item["open"] for item in visible_stats] + [1])

        rows = []
        for stat in visible_stats:
            open_width = stat["open"] / max_open * 100.0
            rows.append(
                """
                <div class="o_dashboard_table_row o_dashboard_table_row_workload">
                    <div class="o_dashboard_table_name" title="{name}">{name}</div>
                    <div class="o_dashboard_small_track">
                        <span class="o_dashboard_small_fill" style="width:{width:.2f}%"></span>
                    </div>
                    <div class="o_dashboard_table_metric">{open_count}</div>
                    <div class="o_dashboard_table_metric o_metric_warn">{overdue}</div>
                </div>
                """.format(
                    name=escape(stat["name"]),
                    width=open_width,
                    open_count=stat["open"],
                    overdue=stat["overdue"],
                )
            )

        return (
            '<div class="o_dashboard_chart_card">'
            '<div class="o_dashboard_table_header o_dashboard_table_header_workload">'
            '<span>Assignee</span><span></span><span>Open</span><span>Overdue</span>'
            "</div>"
            '<div class="o_dashboard_table">{rows}</div>'
            "</div>"
        ).format(rows="".join(rows))

    def _build_overdue_aging_html(
        self,
        task_model,
        running_project_ids,
        reference_date,
        period_start,
        period_end,
        period_start_dt,
        period_end_dt,
    ):
        if not running_project_ids:
            return self._empty_panel("Belum ada data overdue aging.")

        overdue_tasks = task_model.search(self._add_date_range(self._add_datetime_range([
            ("active", "=", True),
            ("project_id", "in", running_project_ids),
            ("stage_id.name", "not in", ["Done", "Cancelled"]),
            ("date_deadline", "!=", False),
            ("date_deadline", "<", reference_date),
        ], period_start_dt, period_end_dt, "create_date"), period_start, period_end))
        if not overdue_tasks:
            return self._empty_panel("Tidak ada overdue task.")

        buckets = {
            "1-3 hari": 0,
            "4-7 hari": 0,
            ">7 hari": 0,
        }
        for task in overdue_tasks:
            deadline_date = self._to_date_value(task.date_deadline)
            if not deadline_date:
                continue
            age = (reference_date - deadline_date).days
            if age <= 3:
                buckets["1-3 hari"] += 1
            elif age <= 7:
                buckets["4-7 hari"] += 1
            else:
                buckets[">7 hari"] += 1

        max_count = max(list(buckets.values()) + [1])
        rows = []
        for label in ["1-3 hari", "4-7 hari", ">7 hari"]:
            count = buckets[label]
            width = count / max_count * 100.0
            rows.append(
                """
                <div class="o_dashboard_bucket_row">
                    <div class="o_dashboard_bucket_label">{label}</div>
                    <div class="o_dashboard_bucket_track">
                        <span class="o_dashboard_bucket_fill" style="width:{width:.2f}%"></span>
                    </div>
                    <div class="o_dashboard_bucket_value">{count}</div>
                </div>
                """.format(
                    label=escape(label),
                    width=width,
                    count=count,
                )
            )

        return (
            '<div class="o_dashboard_chart_card">'
            '<div class="o_dashboard_bucket_chart">{rows}</div>'
            '<div class="o_dashboard_chart_note">Total Overdue: {total}</div>'
            "</div>"
        ).format(rows="".join(rows), total=len(overdue_tasks))

    def _build_deadline_14d_html(
        self,
        task_model,
        running_project_ids,
        reference_date,
        period_start,
        period_end,
        period_start_dt,
        period_end_dt,
    ):
        if not running_project_ids:
            return self._empty_panel("Belum ada data deadline 14 hari.")

        end_date = min(reference_date + timedelta(days=13), period_end)
        due_tasks = task_model.search(self._add_datetime_range([
            ("active", "=", True),
            ("project_id", "in", running_project_ids),
            ("stage_id.name", "not in", ["Done", "Cancelled"]),
            ("date_deadline", "!=", False),
            ("date_deadline", ">=", reference_date),
            ("date_deadline", "<=", end_date),
        ], period_start_dt, period_end_dt, "create_date"))
        if not due_tasks:
            return self._empty_panel("Tidak ada deadline dalam 14 hari ke depan.")

        due_counts = defaultdict(int)
        for task in due_tasks:
            deadline_date = self._to_date_value(task.date_deadline)
            if deadline_date:
                due_counts[deadline_date] += 1

        days = [reference_date + timedelta(days=idx) for idx in range((end_date - reference_date).days + 1)]
        max_value = max([due_counts[day] for day in days] + [1])

        columns = []
        for idx, day in enumerate(days):
            count = due_counts[day]
            height = count / max_value * 100.0
            label = day.strftime("%d/%m") if idx % 3 == 0 or idx == len(days) - 1 else "&nbsp;"
            title = "{} | Due: {}".format(day.strftime("%d %b %Y"), count)
            columns.append(
                """
                <div class="o_dashboard_micro_col" title="{title}">
                    <div class="o_dashboard_micro_bars o_dashboard_single_bar">
                        <span class="o_dashboard_micro_bar_due" style="height:{height:.2f}%"></span>
                    </div>
                    <div class="o_dashboard_micro_label">{label}</div>
                </div>
                """.format(
                    title=escape(title),
                    height=height,
                    label=label,
                )
            )

        return (
            '<div class="o_dashboard_chart_card">'
            '<div class="o_dashboard_micro_legend">'
            '<span><i class="o_legend_dot o_dash_due"></i>Due Tasks</span>'
            "</div>"
            '<div class="o_dashboard_micro_chart">{cols}</div>'
            '<div class="o_dashboard_chart_note">Total due in 14 days: {total}</div>'
            "</div>"
        ).format(cols="".join(columns), total=len(due_tasks))

    def _build_bottleneck_stage_html(self, task_model, running_project_ids, reference_date, period_start_dt, period_end_dt):
        if not running_project_ids:
            return self._empty_panel("Belum ada data bottleneck stage.")

        open_tasks = task_model.search(self._add_datetime_range([
            ("active", "=", True),
            ("project_id", "in", running_project_ids),
            ("stage_id.name", "not in", ["Done", "Cancelled"]),
        ], period_start_dt, period_end_dt, "create_date"))
        if not open_tasks:
            return self._empty_panel("Tidak ada open task untuk dianalisis.")

        stage_stats = defaultdict(lambda: {"name": "", "count": 0, "age_sum": 0})
        for task in open_tasks:
            stage_name = task.stage_id.display_name or "No Stage"
            stage_key = self._normalize_text_key(stage_name) or "no_stage"
            created_date = self._to_local_date(task.create_date) or reference_date
            age_days = max((reference_date - created_date).days, 0)

            stat = stage_stats[stage_key]
            stat["name"] = stat["name"] or stage_name
            stat["count"] += 1
            stat["age_sum"] += age_days

        rows_data = []
        for stat in stage_stats.values():
            avg_age = stat["age_sum"] / stat["count"] if stat["count"] else 0.0
            rows_data.append({
                "name": stat["name"],
                "count": stat["count"],
                "avg_age": avg_age,
            })

        rows_data.sort(key=lambda item: (item["count"], item["avg_age"]), reverse=True)

        rows = []
        for item in rows_data:
            rows.append(
                """
                <div class="o_dashboard_table_row o_dashboard_table_row_3">
                    <div class="o_dashboard_table_name" title="{name}">{name}</div>
                    <div class="o_dashboard_table_metric">{count}</div>
                    <div class="o_dashboard_table_metric">{avg_age:.1f} hari</div>
                </div>
                """.format(
                    name=escape(item["name"]),
                    count=item["count"],
                    avg_age=item["avg_age"],
                )
            )

        return (
            '<div class="o_dashboard_chart_card">'
            '<div class="o_dashboard_table_header o_dashboard_table_header_3">'
            '<span>Stage</span><span>Open</span><span>Avg Age</span>'
            "</div>"
            '<div class="o_dashboard_table">{rows}</div>'
            "</div>"
        ).format(rows="".join(rows))

    def _build_top_risk_projects_html(
        self,
        task_model,
        running_projects,
        reference_date,
        period_start,
        period_end,
        period_start_dt,
        period_end_dt,
    ):
        if not running_projects:
            return self._empty_panel("Belum ada project untuk risk scoring.")

        project_ids = running_projects.ids
        horizon_end = min(reference_date + timedelta(days=13), period_end)
        base_domain = self._add_datetime_range(
            [("active", "=", True), ("project_id", "in", project_ids)],
            period_start_dt,
            period_end_dt,
            "create_date",
        )
        open_domain = base_domain + [("stage_id.name", "not in", ["Done", "Cancelled"])]

        total_data = task_model.read_group(base_domain, ["project_id"], ["project_id"], lazy=False)
        done_data = task_model.read_group(
            base_domain + [("stage_id.name", "=", "Done")],
            ["project_id"],
            ["project_id"],
            lazy=False,
        )
        overdue_data = task_model.read_group(
            self._add_date_range(
                open_domain + [("date_deadline", "!=", False), ("date_deadline", "<", reference_date)],
                period_start,
                period_end,
            ),
            ["project_id"],
            ["project_id"],
            lazy=False,
        )
        due_14_data = task_model.read_group(
            open_domain + [
                ("date_deadline", "!=", False),
                ("date_deadline", ">=", reference_date),
                ("date_deadline", "<=", horizon_end),
            ],
            ["project_id"],
            ["project_id"],
            lazy=False,
        )

        total_map = self._group_count_map(total_data, "project_id")
        done_map = self._group_count_map(done_data, "project_id")
        overdue_map = self._group_count_map(overdue_data, "project_id")
        due_14_map = self._group_count_map(due_14_data, "project_id")

        risk_rows = []
        for project in running_projects:
            total = total_map.get(project.id, 0)
            done = done_map.get(project.id, 0)
            completion = (done / total * 100.0) if total else 0.0
            overdue = overdue_map.get(project.id, 0)
            due_14 = due_14_map.get(project.id, 0)
            completion_gap = ((100.0 - completion) / 10.0) if total else 0.0
            risk_score = (overdue * 3.0) + (due_14 * 2.0) + completion_gap

            if not total and not overdue and not due_14:
                continue

            if risk_score >= 16:
                risk_class = "o_risk_high"
            elif risk_score >= 8:
                risk_class = "o_risk_med"
            else:
                risk_class = "o_risk_low"

            risk_rows.append({
                "name": project.display_name,
                "completion": completion,
                "overdue": overdue,
                "due_14": due_14,
                "score": risk_score,
                "risk_class": risk_class,
            })

        if not risk_rows:
            return self._empty_panel("Belum ada data project yang berisiko.")

        risk_rows.sort(key=lambda item: (item["score"], item["overdue"], item["due_14"]), reverse=True)
        risk_rows = risk_rows[:5]

        rows = []
        for item in risk_rows:
            rows.append(
                """
                <div class="o_dashboard_table_row o_dashboard_table_row_5">
                    <div class="o_dashboard_table_name" title="{name}">{name}</div>
                    <div class="o_dashboard_table_metric">{completion:.1f}%</div>
                    <div class="o_dashboard_table_metric o_metric_warn">{overdue}</div>
                    <div class="o_dashboard_table_metric">{due_14}</div>
                    <div class="o_dashboard_table_metric">
                        <span class="o_risk_badge {risk_class}">{score:.1f}</span>
                    </div>
                </div>
                """.format(
                    name=escape(item["name"]),
                    completion=item["completion"],
                    overdue=item["overdue"],
                    due_14=item["due_14"],
                    score=item["score"],
                    risk_class=item["risk_class"],
                )
            )

        return (
            '<div class="o_dashboard_chart_card">'
            '<div class="o_dashboard_table_header o_dashboard_table_header_5">'
            '<span>Project</span><span>Completion</span><span>Overdue</span><span>Due 14D</span><span>Risk</span>'
            "</div>"
            '<div class="o_dashboard_table">{rows}</div>'
            "</div>"
        ).format(rows="".join(rows))

    def _build_on_time_delivery_html(self, task_model, running_project_ids, period_start_dt, period_end_dt):
        if not running_project_ids:
            return self._empty_panel("Belum ada data on-time delivery.")

        done_tasks = task_model.search(self._add_datetime_range([
            ("active", "=", True),
            ("project_id", "in", running_project_ids),
            ("stage_id.name", "=", "Done"),
            ("date_deadline", "!=", False),
            ("write_date", "!=", False),
        ], period_start_dt, period_end_dt, "write_date"))
        if not done_tasks:
            return self._empty_panel("Belum ada task done dengan deadline.")

        on_time_count = 0
        late_count = 0
        for task in done_tasks:
            done_date = self._to_local_date(task.write_date)
            deadline_date = self._to_date_value(task.date_deadline)
            if not done_date:
                continue
            if not deadline_date:
                continue
            if done_date <= deadline_date:
                on_time_count += 1
            else:
                late_count += 1

        total_closed = on_time_count + late_count
        if not total_closed:
            return self._empty_panel("Belum ada data cukup untuk menghitung on-time rate.")

        on_time_rate = (on_time_count / total_closed) * 100.0
        return (
            '<div class="o_dashboard_chart_card">'
            '<div class="o_dashboard_rate_value">{rate:.1f}%</div>'
            '<div class="o_dashboard_progress_track">'
            '<span class="o_dashboard_progress_fill" style="width:{rate:.2f}%"></span>'
            "</div>"
            '<div class="o_dashboard_rate_meta">'
            '<span>On Time: <strong>{on_time}</strong></span>'
            '<span>Late: <strong>{late}</strong></span>'
            '<span>Total Closed: <strong>{total}</strong></span>'
            "</div>"
            "</div>"
        ).format(rate=on_time_rate, on_time=on_time_count, late=late_count, total=total_closed)


    # ---------- Actions for KPI clicks ----------

    def action_open_projects(self):
        period = self._get_period_context()
        action = self.env.ref("project.open_view_project_all").read()[0]
        action["domain"] = [
            ("active", "=", True),
            ("stage_id.name", "not in", ["Done", "Cancelled"]),
            ("create_date", ">=", period["start_dt"]),
            ("create_date", "<=", period["end_dt"]),
        ]
        return action

    def action_open_tasks(self):
        period = self._get_period_context()
        action = self.env.ref("project.action_view_all_task").read()[0]
        action["domain"] = [
            ("active", "=", True),
            ("stage_id.name", "not in", ["Done", "Cancelled"]),
            ("project_id.active", "=", True),
            ("project_id.stage_id.name", "not in", ["Done", "Cancelled"]),
            ("create_date", ">=", period["start_dt"]),
            ("create_date", "<=", period["end_dt"]),
        ]
        return action

    # def action_open_done_tasks(self):
    #     action = self.env.ref("project.action_view_all_task").read()[0]
    #     action["domain"] = [
    #         ("active", "=", True),
    #         ("stage_id.name", "=", "Done"),
    #         ("project_id.active", "=", True),
    #         ("project_id.stage_id.name", "not in", ["Done", "Cancelled"]),
    #     ]
    #     return action

    def action_open_done_tasks(self):
        period = self._get_period_context()
        action = self.env.ref("project.action_view_all_task").read()[0]

        # Hilangkan default filter "Open" dari action bawaan Project
        ctx = dict(self.env.context)
        ctx.update({
            "search_default_open": 0,
            "search_default_my_tasks": 0,
            # kalau ada filter default lain yang ganggu, aman dimatikan juga
        })
        action["context"] = ctx

        action["domain"] = [
            ("active", "=", True),
            ("stage_id.name", "=", "Done"),
            ("project_id.active", "=", True),
            ("project_id.stage_id.name", "not in", ["Done", "Cancelled"]),
            ("create_date", ">=", period["start_dt"]),
            ("create_date", "<=", period["end_dt"]),
        ]
        return action

    def action_open_overdue_tasks(self):
        period = self._get_period_context()
        action = self.env.ref("project.action_view_all_task").read()[0]
        action["domain"] = [
            ("active", "=", True),
            ("date_deadline", "!=", False),
            ("date_deadline", "<", period["reference_date"]),
            ("date_deadline", ">=", period["start_date"]),
            ("date_deadline", "<=", period["end_date"]),
            ("stage_id.name", "not in", ["Done", "Cancelled"]),
            ("project_id.active", "=", True),
            ("project_id.stage_id.name", "not in", ["Done", "Cancelled"]),
            ("create_date", ">=", period["start_dt"]),
            ("create_date", "<=", period["end_dt"]),
        ]
        return action

    def action_open_due_7_days_tasks(self):
        period = self._get_period_context()
        next_7 = min(period["reference_date"] + timedelta(days=7), period["end_date"])
        action = self.env.ref("project.action_view_all_task").read()[0]
        action["domain"] = [
            ("active", "=", True),
            ("date_deadline", "!=", False),
            ("date_deadline", ">=", period["reference_date"]),
            ("date_deadline", "<=", next_7),
            ("stage_id.name", "not in", ["Done", "Cancelled"]),
            ("project_id.active", "=", True),
            ("project_id.stage_id.name", "not in", ["Done", "Cancelled"]),
            ("create_date", ">=", period["start_dt"]),
            ("create_date", "<=", period["end_dt"]),
        ]
        return action

    def action_open_cancelled_tasks(self):
        period = self._get_period_context()
        action = self.env.ref("project.action_view_all_task").read()[0]

        # matikan default filter bawaan seperti "Open"
        ctx = dict(self.env.context)
        ctx.update({
            "search_default_open": 0,
            "search_default_my_tasks": 0,
        })
        action["context"] = ctx

        action["domain"] = [
            ("active", "=", True),
            ("stage_id.name", "=", "Cancelled"),
            ("project_id.active", "=", True),
            ("project_id.stage_id.name", "not in", ["Done", "Cancelled"]),
            ("create_date", ">=", period["start_dt"]),
            ("create_date", "<=", period["end_dt"]),
        ]
        return action


    def action_open_completion_breakdown(self):
        """Klik KPI Completion % -> tampilkan breakdown per project."""
        period = self._get_period_context()
        Project = self.env["project.project"]
        Task = self.env["project.task"]
        PROJECT_CLOSED = ["Done", "Cancelled"]

        # bersihin data transient lama
        self.env["project.completion.line"].search([("create_uid", "=", self.env.uid)]).unlink()

        running_projects = Project.search([
            ("active", "=", True),
            ("stage_id.name", "not in", PROJECT_CLOSED),
            ("create_date", ">=", period["start_dt"]),
            ("create_date", "<=", period["end_dt"]),
        ])

        for project in running_projects:
            tasks = Task.search([
                ("project_id", "=", project.id),
                ("create_date", ">=", period["start_dt"]),
                ("create_date", "<=", period["end_dt"]),
            ])
            total = len(tasks)
            done = len(tasks.filtered(lambda t: t.stage_id.name == "Done"))
            completion = (done / total * 100.0) if total else 0.0

            self.env["project.completion.line"].create({
                "project_id": project.id,
                "total_tasks": total,
                "done_tasks": done,
                "completion": completion,
            })

        view_id = self.env.ref("dashboard_project.view_project_completion_list").id
        return {
            "type": "ir.actions.act_window",
            "name": "Project Completion Breakdown",
            "res_model": "project.completion.line",
            "view_mode": "list",
            "views": [(view_id, "list")],
            "target": "current",
        }

class ProjectCompletionLine(models.TransientModel):
    _name = "project.completion.line"
    _description = "Project Completion Breakdown"

    project_id = fields.Many2one("project.project", string="Project")
    total_tasks = fields.Integer(string="Total Tasks")
    done_tasks = fields.Integer(string="Done Tasks")
    completion = fields.Float(string="Completion %")
