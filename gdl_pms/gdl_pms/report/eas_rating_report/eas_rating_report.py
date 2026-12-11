import frappe
from frappe import _

from gdl_pms.eas_rating_report import get_eas_report_rows


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = get_columns()
	_, data = get_eas_report_rows(
		cycle=filters.get("cycle"),
		calendar_year=filters.get("calendar_year"),
		branch=filters.get("branch"),
		grade_group=filters.get("grade_group"),
		appraisal_status=filters.get("appraisal_status"),
		perc_case=filters.get("perc_case"),
	)
	return columns, data


def get_columns():
	return [
		{"fieldname": "sl", "label": _("Sl."), "fieldtype": "Int", "width": 55},
		{"fieldname": "employee", "label": _("Employee ID"), "fieldtype": "Link", "options": "Employee", "width": 120},
		{"fieldname": "employee_name", "label": _("Employee Name"), "fieldtype": "Data", "width": 170},
		{"fieldname": "grade", "label": _("Grade"), "fieldtype": "Data", "width": 120},
		{"fieldname": "grade_group", "label": _("Group"), "fieldtype": "Data", "width": 95},
		{"fieldname": "office_branch", "label": _("Office / Branch"), "fieldtype": "Data", "width": 130},
		{"fieldname": "date_of_joining", "label": _("Date of Joining"), "fieldtype": "Date", "width": 110},
		{"fieldname": "probation_end_date", "label": _("Probation End Date"), "fieldtype": "Date", "width": 115},
		{"fieldname": "eas_period_from", "label": _("EAS Period From"), "fieldtype": "Date", "width": 115},
		{"fieldname": "eas_period_to", "label": _("EAS Period To"), "fieldtype": "Date", "width": 110},
		{"fieldname": "target_self", "label": _("Target Self"), "fieldtype": "Float", "precision": 2, "width": 100},
		{"fieldname": "target_supervisor", "label": _("Target Sup"), "fieldtype": "Float", "precision": 2, "width": 100},
		{"fieldname": "target_reviewer", "label": _("Target Rev"), "fieldtype": "Float", "precision": 2, "width": 100},
		{"fieldname": "comp_self", "label": _("Comp Self"), "fieldtype": "Float", "precision": 2, "width": 95},
		{"fieldname": "comp_supervisor", "label": _("Comp Sup"), "fieldtype": "Float", "precision": 2, "width": 95},
		{"fieldname": "comp_reviewer", "label": _("Comp Rev"), "fieldtype": "Float", "precision": 2, "width": 95},
		{"fieldname": "total_eas_score", "label": _("Total EAS Score"), "fieldtype": "Float", "precision": 2, "width": 120},
		{"fieldname": "level", "label": _("Level"), "fieldtype": "Int", "width": 70},
		{"fieldname": "classification", "label": _("Classification"), "fieldtype": "Data", "width": 125},
		{"fieldname": "perc_case", "label": _("PERC Case"), "fieldtype": "Data", "width": 90},
		{"fieldname": "remarks", "label": _("Remarks"), "fieldtype": "Data", "width": 200},
	]
