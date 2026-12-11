frappe.query_reports["EAS Rating Report"] = {
	filters: [
		{
			fieldname: "cycle",
			label: __("Appraisal Cycle"),
			fieldtype: "Link",
			options: "PMS Appraisal Cycle",
			on_change: function(query_report) {
				const cycle = query_report.get_filter_value("cycle");
				if (cycle) {
					frappe.db.get_value("PMS Appraisal Cycle", cycle, "calendar_year").then(r => {
						if (r && r.message && r.message.calendar_year) {
							query_report.set_filter_value("calendar_year", r.message.calendar_year);
						}
					});
				}
				query_report.refresh();
			}
		},
		{
			fieldname: "calendar_year",
			label: __("Calendar Year"),
			fieldtype: "Data"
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
