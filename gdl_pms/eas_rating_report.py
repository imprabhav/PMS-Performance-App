import io
import os
from copy import copy

import frappe
import openpyxl
from frappe import _
from frappe.utils import flt, getdate

from gdl_pms.scoring_engine import get_band

BAND_TO_LEVEL = {
	"Unacceptable": 1,
	"Satisfactory": 2,
	"Good": 3,
	"Commendable": 4,
	"Outstanding": 5,
}


def _ensure_hr_admin():
	user = frappe.session.user
	if user == "Administrator":
		return
	roles = set(frappe.get_roles(user))
	if not roles.intersection({"PMS HR Admin", "HR Admin", "HR Manager", "System Manager"}):
		frappe.throw(_("Only HR Admin is allowed to generate the EAS Rating Report."), frappe.PermissionError)


@frappe.whitelist()
def get_eas_report_filter_options():
	"""Return Cycles, Branches, and Grade Groups for the EAS Rating Report download dialog."""
	_ensure_hr_admin()
	cycles = frappe.get_all(
		"PMS Appraisal Cycle",
		fields=["name", "cycle_name", "calendar_year", "status", "grade_group", "start_date", "end_date"],
		order_by="creation desc",
	)
	branches = frappe.get_all(
		"Employee",
		filters={"branch": ["is", "set"]},
		distinct=True,
		pluck="branch",
		order_by="branch asc",
	)
	grade_groups = frappe.get_all("PMS Grade Group", pluck="name", order_by="name asc")
	return {
		"cycles": cycles,
		"branches": [b for b in branches if b],
		"grade_groups": [g for g in grade_groups if g],
	}


def _copy_row_style(ws, src_row, dst_row, max_col=21):
	if src_row == dst_row:
		return
	ws.row_dimensions[dst_row].height = ws.row_dimensions[src_row].height
	for col in range(1, max_col + 1):
		src = ws.cell(src_row, col)
		dst = ws.cell(dst_row, col)
		if src.has_style:
			dst.font = copy(src.font)
			dst.fill = copy(src.fill)
			dst.border = copy(src.border)
			dst.alignment = copy(src.alignment)
			dst.number_format = src.number_format


def _clear_data_rows(ws, start_row=10, max_col=21):
	for r in range(start_row, ws.max_row + 1):
		for c in range(1, max_col + 1):
			ws.cell(r, c).value = None


def _get_employee_field_set():
	meta = frappe.get_meta("Employee")
	return {f.fieldname for f in meta.fields}


def get_eas_report_rows(
	cycle=None,
	calendar_year=None,
	branch=None,
	grade_group=None,
	appraisal_status=None,
	perc_case=None,
):
	"""Return (cycle_doc, structured_rows) shared by both Script Report and Excel export."""
	cycle_doc = frappe.get_doc("PMS Appraisal Cycle", cycle) if cycle else None

	app_filters = {}
	if cycle:
		app_filters["cycle"] = cycle
	if grade_group and grade_group != "All":
		app_filters["grade_group"] = grade_group
	if appraisal_status:
		app_filters["appraisal_status"] = appraisal_status

	appraisals = frappe.get_all(
		"PMS Appraisal",
		filters=app_filters,
		fields=[
			"name",
			"employee",
			"employee_name",
			"grade_group",
			"cycle",
			"appraisal_status",
			"plan_status",
			"total_score",
			"rating_band",
			"perc_case",
			"dispute_flag",
			"employee_overall_remarks",
			"supervisor_overall_remarks",
			"reviewer_overall_remarks",
		],
		order_by="employee_name asc, name asc",
	)

	emp_ids = list({a.employee for a in appraisals if a.employee})
	emp_fields_available = _get_employee_field_set()
	emp_query_fields = ["name", "employee_name", "department", "branch", "date_of_joining", "final_confirmation_date", "grade_group"]
	for opt_field in ("grade", "designation"):
		if opt_field in emp_fields_available:
			emp_query_fields.append(opt_field)

	emp_map = {}
	if emp_ids:
		for e in frappe.get_all("Employee", filters={"name": ["in", emp_ids]}, fields=emp_query_fields):
			emp_map[e.name] = e

	cycle_map = {}
	cycle_ids = list({a.cycle for a in appraisals if a.cycle})
	if cycle_ids:
		for c in frappe.get_all(
			"PMS Appraisal Cycle",
			filters={"name": ["in", cycle_ids]},
			fields=["name", "calendar_year", "start_date", "end_date"],
		):
			cycle_map[c.name] = c

	app_names = [a.name for a in appraisals]
	targets_by_parent = {}
	comps_by_parent = {}
	if app_names:
		for t in frappe.get_all(
			"PMS Target",
			filters={"parent": ["in", app_names]},
			fields=["parent", "self_score", "supervisor_score", "reviewer_score"],
		):
			targets_by_parent.setdefault(t.parent, []).append(t)

		for c in frappe.get_all(
			"PMS Competency Score",
			filters={"parent": ["in", app_names]},
			fields=["parent", "self_rating", "supervisor_rating", "reviewer_rating"],
		):
			comps_by_parent.setdefault(c.parent, []).append(c)

	rows = []
	sl = 0
	for a in appraisals:
		emp = emp_map.get(a.employee) or frappe._dict()
		c_info = cycle_map.get(a.cycle) or frappe._dict()

		if calendar_year and str(c_info.get("calendar_year") or "") != str(calendar_year).strip():
			continue

		office = emp.get("branch") or emp.get("department") or ""
		if branch and branch != "All" and office != branch:
			continue

		perc_flag = "Yes" if a.perc_case else "No"
		if perc_case and perc_case != "All" and perc_flag != perc_case:
			continue

		sl += 1
		t_rows = targets_by_parent.get(a.name, [])
		c_rows = comps_by_parent.get(a.name, [])

		has_self = any(flt(t.self_score) > 0 for t in t_rows) or any(flt(c.self_rating) > 0 for c in c_rows) or (
			a.appraisal_status in (
				"Pending Supervisor Review",
				"Pending Employee Acceptance",
				"Disputed - Pending Reviewer",
				"Reviewer Resolved - Pending Employee Decision",
				"Appraisal Accepted",
				"Under PERC Review",
				"Finalized & Locked",
			)
		)
		has_sup = any(flt(t.supervisor_score) > 0 for t in t_rows) or any(flt(c.supervisor_rating) > 0 for c in c_rows) or (
			a.appraisal_status in (
				"Pending Employee Acceptance",
				"Disputed - Pending Reviewer",
				"Reviewer Resolved - Pending Employee Decision",
				"Appraisal Accepted",
				"Under PERC Review",
				"Finalized & Locked",
			)
		)
		has_rev = any(flt(t.reviewer_score) > 0 for t in t_rows) or any(flt(c.reviewer_rating) > 0 for c in c_rows) or bool(a.dispute_flag)

		t_self = round(sum(flt(t.self_score) for t in t_rows), 2) if (t_rows and has_self) else None
		t_sup = round(sum(flt(t.supervisor_score) for t in t_rows), 2) if (t_rows and has_sup) else None
		t_rev = round(sum(flt(t.reviewer_score) for t in t_rows), 2) if (t_rows and has_rev) else None

		c_self = round(sum(flt(c.self_rating) for c in c_rows), 2) if (c_rows and has_self) else None
		c_sup = round(sum(flt(c.supervisor_rating) for c in c_rows), 2) if (c_rows and has_sup) else None
		c_rev = round(sum(flt(c.reviewer_rating) for c in c_rows), 2) if (c_rows and has_rev) else None

		total_score = round(flt(a.total_score), 2) if (has_sup or flt(a.total_score) > 0) else None
		classification = a.rating_band or (get_band(total_score) if total_score is not None else None)
		level = BAND_TO_LEVEL.get(classification) if classification else None
		remarks = a.reviewer_overall_remarks or a.supervisor_overall_remarks or a.employee_overall_remarks or a.appraisal_status or ""

		rows.append({
			"sl": sl,
			"appraisal": a.name,
			"employee": a.employee,
			"employee_name": a.employee_name or emp.get("employee_name") or "",
			"grade": emp.get("grade") or emp.get("designation") or "",
			"grade_group": a.grade_group or emp.get("grade_group") or "",
			"office_branch": office,
			"date_of_joining": getdate(emp.get("date_of_joining")) if emp.get("date_of_joining") else None,
			"probation_end_date": getdate(emp.get("final_confirmation_date")) if emp.get("final_confirmation_date") else None,
			"eas_period_from": getdate(c_info.get("start_date")) if c_info.get("start_date") else None,
			"eas_period_to": getdate(c_info.get("end_date")) if c_info.get("end_date") else None,
			"target_self": t_self,
			"target_supervisor": t_sup,
			"target_reviewer": t_rev,
			"comp_self": c_self,
			"comp_supervisor": c_sup,
			"comp_reviewer": c_rev,
			"total_eas_score": total_score,
			"level": level,
			"classification": classification,
			"perc_case": perc_flag,
			"remarks": remarks,
		})

	return cycle_doc, rows


def _build_report_workbook(
	cycle=None,
	calendar_year=None,
	branch=None,
	grade_group=None,
	appraisal_status=None,
	perc_case=None,
):
	template_path = os.path.join(frappe.get_app_path("gdl_pms"), "templates", "GDL_EAS_Rating_Report.xlsx")
	if not os.path.exists(template_path):
		frappe.throw(_("EAS Rating Report template not found at {0}").format(template_path))

	wb = openpyxl.load_workbook(template_path)
	ws = wb["EAS Rating Report"]

	cycle_doc, rows = get_eas_report_rows(
		cycle=cycle,
		calendar_year=calendar_year,
		branch=branch,
		grade_group=grade_group,
		appraisal_status=appraisal_status,
		perc_case=perc_case,
	)

	# Populate header metadata (rows 3-5)
	year_val = calendar_year or (cycle_doc.calendar_year if cycle_doc else None)
	ws["C3"] = int(year_val) if (year_val and str(year_val).isdigit()) else (year_val or "All")
	ws["F3"] = branch or "All"
	ws["C4"] = (cycle_doc.cycle_name or cycle_doc.name) if cycle_doc else "All Cycles"
	ws["F4"] = grade_group or (cycle_doc.grade_group if cycle_doc and cycle_doc.grade_group else "All")
	ws["C5"] = getdate(cycle_doc.start_date) if (cycle_doc and cycle_doc.start_date) else None
	ws["F5"] = getdate(cycle_doc.end_date) if (cycle_doc and cycle_doc.end_date) else None

	# Clear sample rows while keeping row 10 styles to clone
	_clear_data_rows(ws, start_row=10, max_col=21)

	for idx, row in enumerate(rows, start=1):
		r = 9 + idx
		if r > 10:
			_copy_row_style(ws, 10, r, max_col=21)

		row_values = [
			row["sl"],
			row["employee"],
			row["employee_name"],
			row["grade"],
			row["grade_group"],
			row["office_branch"],
			row["date_of_joining"],
			row["probation_end_date"],
			row["eas_period_from"],
			row["eas_period_to"],
			row["target_self"],
			row["target_supervisor"],
			row["target_reviewer"],
			row["comp_self"],
			row["comp_supervisor"],
			row["comp_reviewer"],
			row["total_eas_score"],
			row["level"],
			row["classification"],
			row["perc_case"],
			row["remarks"],
		]
		for col_idx, val in enumerate(row_values, start=1):
			ws.cell(r, col_idx).value = val

	buf = io.BytesIO()
	wb.save(buf)
	buf.seek(0)
	return buf.getvalue()


@frappe.whitelist()
def download_eas_rating_report(
	cycle=None,
	calendar_year=None,
	branch=None,
	grade_group=None,
	appraisal_status=None,
	perc_case=None,
):
	"""Generate and stream the GDL EAS Rating Report (.xlsx) for HR Admin."""
	_ensure_hr_admin()
	xlsx_bytes = _build_report_workbook(
		cycle=cycle,
		calendar_year=calendar_year,
		branch=branch,
		grade_group=grade_group,
		appraisal_status=appraisal_status,
		perc_case=perc_case,
	)

	slug = (cycle or calendar_year or "All_Cycles").replace(" ", "_")
	frappe.local.response.filename = f"GDL_EAS_Rating_Report_{slug}.xlsx"
	frappe.local.response.filecontent = xlsx_bytes
	frappe.local.response.type = "binary"


def extend_bootinfo(bootinfo):
	"""Ensure GDL PMS sidebar Report links carry report metadata and apply PMS Settings app title/logo."""
	try:
		if frappe.db.exists("DocType", "PMS Settings"):
			app_title = (frappe.db.get_single_value("PMS Settings", "app_title") or "PMS").strip() or "PMS"
			app_logo = frappe.db.get_single_value("PMS Settings", "app_logo") or "/assets/gdl_pms/pms_logo.svg"
			for app_entry in bootinfo.get("app_data") or []:
				if isinstance(app_entry, dict) and app_entry.get("app_name") == "gdl_pms":
					app_entry["app_title"] = app_title
					app_entry["app_logo_url"] = app_logo
			for icon_entry in bootinfo.get("desktop_icons") or []:
				if isinstance(icon_entry, dict) and (icon_entry.get("name") == "GDL PMS" or icon_entry.get("app") == "gdl_pms"):
					icon_entry["label"] = app_title
					icon_entry["logo_url"] = app_logo
	except Exception:
		pass

	try:
		for container_key in ("module_sidebars", "workspace_sidebar_item"):
			container = bootinfo.get(container_key)
			if not isinstance(container, dict):
				continue
			for sb_key in ("GDL PMS", "gdl pms"):
				sb = container.get(sb_key)
				if not isinstance(sb, dict):
					continue
				for item in sb.get("items") or []:
					if item.get("link_type") == "Report" and item.get("link_to") and not item.get("report"):
						report_name = item.get("link_to")
						if frappe.has_permission("Report", "read", report_name):
							meta = frappe.db.get_value(
								"Report",
								report_name,
								["report_type", "ref_doctype"],
								as_dict=True,
							)
							if meta:
								item["report"] = {
									"report_type": meta.report_type,
									"ref_doctype": meta.ref_doctype,
								}
	except Exception:
		pass
