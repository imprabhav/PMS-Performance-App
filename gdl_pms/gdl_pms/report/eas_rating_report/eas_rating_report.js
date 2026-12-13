frappe.query_reports["EAS Rating Report"] = {
	filters: [
		{
			fieldname: "calendar_year",
			label: __("Calendar Year"),
			fieldtype: "Select",
			options: ["", "2025", "2026", "2027", "2028", "2029", "2030"],
			on_change: function(query_report) {
				const year = (query_report.get_filter_value("calendar_year") || "").toString().trim();
				const cycle = query_report.get_filter_value("cycle");
				if (cycle && year) {
					frappe.db.get_value("PMS Appraisal Cycle", cycle, "calendar_year").then(r => {
						const c_year = (r && r.message && r.message.calendar_year ? String(r.message.calendar_year) : "").trim();
						if (c_year && c_year !== year) {
							query_report.set_filter_value("cycle", "");
						} else {
							query_report.refresh();
						}
					});
				} else {
					query_report.refresh();
				}
			}
		},
		{
			fieldname: "cycle",
			label: __("Appraisal Cycle"),
			fieldtype: "Link",
			options: "PMS Appraisal Cycle",
			get_query: function() {
				const year = (frappe.query_report && frappe.query_report.get_filter_value("calendar_year") || "").toString().trim();
				if (year) {
					return { filters: { calendar_year: year } };
				}
				return {};
			},
			on_change: function(query_report) {
				const cycle = query_report.get_filter_value("cycle");
				if (cycle) {
					frappe.db.get_value("PMS Appraisal Cycle", cycle, "calendar_year").then(r => {
						const c_year = (r && r.message && r.message.calendar_year ? String(r.message.calendar_year) : "").trim();
						const cur_year = (query_report.get_filter_value("calendar_year") || "").toString().trim();
						if (c_year && c_year !== cur_year) {
							query_report.set_filter_value("calendar_year", c_year);
						} else {
							query_report.refresh();
						}
					});
				} else {
					query_report.refresh();
				}
			}
		},
		{
			fieldname: "branch",
			label: __("Office / Branch"),
			fieldtype: "Link",
			options: "Branch"
		},
		{
			fieldname: "grade_group",
			label: __("Grade Group"),
			fieldtype: "Link",
			options: "PMS Grade Group"
		},
		{
			fieldname: "appraisal_status",
			label: __("Appraisal Status"),
			fieldtype: "Select",
			options: [
				"",
				"Not Activated",
				"Self-Assessment Pending",
				"Pending Supervisor Review",
				"Pending Employee Acceptance",
				"Disputed - Pending Reviewer",
				"Reviewer Resolved - Pending Employee Decision",
				"Appraisal Accepted",
				"Under PERC Review",
				"Finalized & Locked"
			]
		},
		{
			fieldname: "perc_case",
			label: __("PERC Case"),
			fieldtype: "Select",
			options: ["All", "Yes", "No"],
			default: "All"
		}
	],
	onload: function(report) {
		frappe.call({
			method: "gdl_pms.eas_rating_report.get_eas_report_filter_options",
			callback: function(r) {
				const cycles = (r && r.message && r.message.cycles) || [];
				const years = Array.from(new Set(cycles.map(c => c.calendar_year).filter(Boolean).map(String))).sort().reverse();
				if (years.length) {
					const year_filter = report.get_filter("calendar_year");
					if (year_filter) {
						year_filter.df.options = [""].concat(years);
						year_filter.refresh();
					}
				}
			}
		});
		report.page.add_inner_button(__("Download EAS Excel (.xlsx)"), function() {
			const filters = report.get_values() || {};
			const params = new URLSearchParams();
			if (filters.cycle) params.append("cycle", filters.cycle);
			if (filters.calendar_year) params.append("calendar_year", filters.calendar_year);
			if (filters.branch) params.append("branch", filters.branch);
			if (filters.grade_group) params.append("grade_group", filters.grade_group);
			if (filters.appraisal_status) params.append("appraisal_status", filters.appraisal_status);
			if (filters.perc_case && filters.perc_case !== "All") params.append("perc_case", filters.perc_case);
			const url = "/api/method/gdl_pms.eas_rating_report.download_eas_rating_report" + (params.toString() ? "?" + params.toString() : "");
			window.open(url, "_blank");
		}).addClass("btn-primary");
	}
};
