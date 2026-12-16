"""
GDL Performance Management System - Central In-App Notification Service
================================================================================
Manages Frappe native in-app notifications (Notification Log with Bell Icon badge)
for PMS Appraisal Cycles, Performance Plans, and Appraisal workflow milestones.
"""

import frappe
from frappe import _


def _get_employee_user_id(emp_id):
	"""
	Helper to resolve an active Frappe User ID for a given Employee ID.
	"""
	if not emp_id:
		return None

	user_id = frappe.db.get_value("Employee", emp_id, "user_id")
	if not user_id:
		user_id = frappe.db.get_value("Employee", emp_id, "company_email")

	if user_id and frappe.db.exists("User", {"name": user_id, "enabled": 1}):
		return user_id

	return None


def send_in_app_notification(
	for_user,
	title,
	description,
	document_type=None,
	document_name=None,
	subject=None,
	dedupe=True,
	from_user=None
):
	"""
	Creates a Frappe native Notification Log for the given user.
	Triggers real-time notification badge on user's desk bell icon.
	"""
	if not for_user or not frappe.db.exists("User", {"name": for_user, "enabled": 1}):
		return None

	# If deduplication requested, prevent creating identical notification
	if dedupe:
		filters = {
			"for_user": for_user,
			"title": title
		}
		if document_type:
			filters["document_type"] = document_type
		if document_name:
			filters["document_name"] = document_name

		if frappe.db.exists("Notification Log", filters):
			return None

	sender = from_user or (frappe.session.user if getattr(frappe, "session", None) and frappe.session.user else "Administrator")

	try:
		notif = frappe.new_doc("Notification Log")
		notif.type = "Alert"
		notif.document_type = document_type
		notif.document_name = document_name
		notif.subject = subject or title
		notif.title = title
		notif.description = description
		notif.email_content = description
		notif.for_user = for_user
		notif.from_user = sender
		notif.read = 0
		notif.insert(ignore_permissions=True)
		return notif
	except Exception as e:
		frappe.logger("gdl_pms_notifications").error(f"Failed to create Notification Log for {for_user}: {str(e)}")
		return None


# ==============================================================================
# APPRAISAL CYCLE NOTIFICATIONS
# ==============================================================================

def notify_cycle_employees_to_plan(cycle_doc, force=False):
	"""
	Notifies all applicable employees in an appraisal cycle to create their Performance Plan.
	Called when HR Admin creates or saves an appraisal cycle.
	"""
	if isinstance(cycle_doc, str):
		cycle_doc = frappe.get_doc("PMS Appraisal Cycle", cycle_doc)

	if not cycle_doc:
		return 0

	# Don't notify on closed cycles
	if cycle_doc.status == "Closed":
		return 0

	cycle_title = cycle_doc.cycle_name or cycle_doc.name
	title = f"Create Performance Plan: {cycle_title}"
	subject = f"Action Required: Create Performance Plan for Cycle {cycle_title}"
	description = f"Appraisal cycle '{cycle_title}' has been initiated. Please create and submit your Performance Plan."

	notified_count = 0
	employees = getattr(cycle_doc, "applicable_employees", []) or []

	for row in employees:
		emp_id = getattr(row, "employee", None) or (row.get("employee") if isinstance(row, dict) else None)
		if not emp_id:
			continue

		# If already created an appraisal for this cycle and not forced, skip
		app_status = getattr(row, "appraisal_status", None) or (row.get("appraisal_status") if isinstance(row, dict) else None)
		if not force and app_status and app_status not in ["Not Created", "Draft"]:
			continue

		user_id = _get_employee_user_id(emp_id)
		if not user_id:
			continue

		notif = send_in_app_notification(
			for_user=user_id,
			title=title,
			description=description,
			document_type="PMS Appraisal Cycle",
			document_name=cycle_doc.name,
			subject=subject,
			dedupe=not force
		)
		if notif:
			notified_count += 1

	return notified_count


def notify_cycle_employees_appraisal_open(cycle_doc, activated_plan_names):
	"""
	Notifies employees and supervisors when the Appraisal Phase (Self-Rating) is activated for a cycle.
	"""
	if isinstance(cycle_doc, str):
		cycle_doc = frappe.get_doc("PMS Appraisal Cycle", cycle_doc)

	if not cycle_doc or not activated_plan_names:
		return 0

	cycle_title = cycle_doc.cycle_name or cycle_doc.name
	emp_title = f"Appraisal Phase Active: {cycle_title}"
	emp_subject = f"Action Required: Submit Self-Assessment for {cycle_title}"
	emp_desc = f"Appraisal evaluation phase for '{cycle_title}' is now open. Please complete and submit your self-assessment."

	notified_count = 0
	plans = frappe.get_all(
		"PMS Appraisal",
		filters={"name": ["in", list(activated_plan_names)]},
		fields=["name", "employee", "employee_name", "supervisor_snapshot"]
	)

	for p in plans:
		emp_user = _get_employee_user_id(p.employee)
		if emp_user:
			send_in_app_notification(
				for_user=emp_user,
				title=emp_title,
				description=emp_desc,
				document_type="PMS Appraisal",
				document_name=p.name,
				subject=emp_subject,
				dedupe=True
			)
			notified_count += 1

		if p.supervisor_snapshot:
			sup_user = _get_employee_user_id(p.supervisor_snapshot)
			if sup_user:
				send_in_app_notification(
					for_user=sup_user,
					title=f"Appraisal Open: {p.employee_name}",
					description=f"Appraisal phase has opened for {p.employee_name}. Self-assessment is in progress.",
					document_type="PMS Appraisal",
					document_name=p.name,
					subject=f"Appraisal Evaluation Open for {p.employee_name}",
					dedupe=True
				)

	return notified_count


# ==============================================================================
# PMS APPRAISAL WORKFLOW NOTIFICATIONS
# ==============================================================================

def notify_in_app_plan_submitted(appraisal_doc, supervisor_user):
	"""Employee submits targets -> notify supervisor"""
	emp_name = appraisal_doc.get("employee_name") or appraisal_doc.get("employee")
	title = f"Plan Review Required: {emp_name}"
	subject = f"Action Required: Performance Plan Submitted by {emp_name}"
	description = f"{emp_name} has submitted their Performance Plan ({appraisal_doc.name}) for your review and approval."
	return send_in_app_notification(
		for_user=supervisor_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_plan_forwarded_reviewer(appraisal_doc, reviewer_user):
	"""Supervisor approves plan -> forwarded to reviewer"""
	emp_name = appraisal_doc.get("employee_name") or appraisal_doc.get("employee")
	title = f"Plan Review Required (2nd Level): {emp_name}"
	subject = f"Action Required: Performance Plan Forwarded ({emp_name})"
	description = f"Performance Plan for {emp_name} ({appraisal_doc.name}) was approved by supervisor and forwarded for your reviewer approval."
	return send_in_app_notification(
		for_user=reviewer_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_plan_approved(appraisal_doc, employee_user):
	"""Plan approved -> notify employee"""
	cycle_label = appraisal_doc.get("cycle_name") or appraisal_doc.cycle
	title = f"Performance Plan Approved ({appraisal_doc.name})"
	subject = f"Approved: Performance Plan ({appraisal_doc.name})"
	description = f"Your Performance Plan for cycle '{cycle_label}' has been approved and is now active in Monitoring phase."
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_plan_supervisor_approved(appraisal_doc, employee_user):
	"""Supervisor approves plan and forwards to reviewer -> notify employee"""
	cycle_label = appraisal_doc.get("cycle_name") or appraisal_doc.cycle
	title = f"Performance Plan Approved by Supervisor ({appraisal_doc.name})"
	subject = f"Supervisor Approved: Performance Plan ({appraisal_doc.name})"
	description = f"Your Performance Plan for cycle '{cycle_label}' has been approved by your Supervisor and forwarded to your Reviewer for final approval."
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_amendment_approved(amendment_doc, employee_user, stage="final"):
	"""Plan Amendment approved (by Supervisor or Reviewer) -> notify employee"""
	if stage == "supervisor_forwarded":
		title = f"Plan Amendment Approved by Supervisor ({amendment_doc.name})"
		subject = f"Supervisor Approved: Plan Amendment ({amendment_doc.name})"
		description = f"Your Plan Amendment ({amendment_doc.name}) has been approved by your Supervisor and forwarded to your Reviewer for final approval."
	else:
		title = f"Plan Amendment Approved ({amendment_doc.name})"
		subject = f"Approved: Plan Amendment ({amendment_doc.name})"
		description = f"Your Plan Amendment ({amendment_doc.name}) has been approved and applied to your Performance Plan."
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type="PMS Plan Amendment",
		document_name=amendment_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_amendment_submitted(amendment_doc, supervisor_user):
	"""Employee submits Plan Amendment -> notify Supervisor"""
	emp_name = amendment_doc.get("employee_name") or amendment_doc.get("employee")
	title = f"Plan Amendment Pending Approval: {emp_name}"
	subject = f"Action Required: Plan Amendment Submitted ({emp_name})"
	description = f"{emp_name} has submitted a Plan Amendment ({amendment_doc.name}) for your review and approval."
	return send_in_app_notification(
		for_user=supervisor_user,
		title=title,
		description=description,
		document_type="PMS Plan Amendment",
		document_name=amendment_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_amendment_forwarded_reviewer(amendment_doc, reviewer_user):
	"""Supervisor approves Plan Amendment -> notify Reviewer"""
	emp_name = amendment_doc.get("employee_name") or amendment_doc.get("employee")
	title = f"Plan Amendment Review Required (2nd Level): {emp_name}"
	subject = f"Action Required: Plan Amendment Forwarded ({emp_name})"
	description = f"Plan Amendment ({amendment_doc.name}) for {emp_name} was approved by Supervisor and forwarded for your final Reviewer approval."
	return send_in_app_notification(
		for_user=reviewer_user,
		title=title,
		description=description,
		document_type="PMS Plan Amendment",
		document_name=amendment_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_amendment_returned(amendment_doc, employee_user, remark, returned_by_role="Supervisor"):
	"""Supervisor or Reviewer returns Plan Amendment -> notify Employee"""
	title = f"Plan Amendment Returned by {returned_by_role}"
	subject = f"Revision Required: Plan Amendment ({amendment_doc.name})"
	desc_remark = f" Reason: '{remark}'" if remark else ""
	description = f"Your Plan Amendment ({amendment_doc.name}) has been returned by your {returned_by_role} for revision.{desc_remark} Please update and re-submit."
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type="PMS Plan Amendment",
		document_name=amendment_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_plan_returned(appraisal_doc, employee_user, remark, returned_by_role="Supervisor"):
	"""Plan returned -> notify employee"""
	title = f"Performance Plan Returned by {returned_by_role}"
	subject = f"Revision Required: Performance Plan ({appraisal_doc.name})"
	desc_remark = f" Reason: '{remark}'" if remark else ""
	description = f"Your Performance Plan has been returned by your {returned_by_role} for revision.{desc_remark} Please update and re-submit."
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_self_assessment_submitted(appraisal_doc, supervisor_user):
	"""Employee submits self-assessment -> notify supervisor"""
	emp_name = appraisal_doc.get("employee_name") or appraisal_doc.get("employee")
	title = f"Self-Assessment Completed: {emp_name}"
	subject = f"Action Required: Self-Assessment Submitted by {emp_name}"
	description = f"{emp_name} has submitted their Self-Assessment for appraisal {appraisal_doc.name}. Your supervisor evaluation scoring is now required."
	return send_in_app_notification(
		for_user=supervisor_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_supervisor_scores_submitted(appraisal_doc, employee_user):
	"""Supervisor submits evaluation -> notify employee"""
	title = f"Appraisal Evaluation Scores Ready ({appraisal_doc.name})"
	subject = f"Review Ready: Supervisor Evaluation Completed ({appraisal_doc.name})"
	description = "Your supervisor has submitted evaluation scores for your appraisal. Please log in to review and accept or dispute."
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_supervisor_scores_submitted_reviewer(appraisal_doc, reviewer_user):
	"""Supervisor submits appraisal scores -> notify reviewer (FYI)"""
	emp_name = appraisal_doc.get("employee_name") or appraisal_doc.get("employee")
	title = f"Supervisor Rating Submitted: {emp_name}"
	subject = f"Supervisor Evaluation Submitted: {emp_name} ({appraisal_doc.name})"
	description = f"Supervisor has submitted appraisal ratings for {emp_name} ({appraisal_doc.name}). It is currently awaiting employee acceptance before your review."
	return send_in_app_notification(
		for_user=reviewer_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_reviewer_review_pending(appraisal_doc, reviewer_user):
	"""Employee accepts supervisor scores -> notify reviewer to evaluate"""
	emp_name = appraisal_doc.get("employee_name") or appraisal_doc.get("employee")
	title = f"Appraisal Review Pending: {emp_name}"
	subject = f"Action Required: Appraisal Ready for Reviewer Evaluation ({emp_name})"
	description = f"{emp_name} has accepted supervisor scores for {appraisal_doc.name}. Please complete your Reviewer evaluation and scoring."
	return send_in_app_notification(
		for_user=reviewer_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_reviewer_decision_submitted(appraisal_doc, employee_user):
	"""Reviewer submits appraisal decision/review -> notify employee"""
	title = f"Reviewer Evaluation Completed ({appraisal_doc.name})"
	subject = f"Action Required: Reviewer Evaluation Ready ({appraisal_doc.name})"
	description = f"Your Reviewer has completed the appraisal evaluation for {appraisal_doc.name} (Score: {appraisal_doc.total_score}, Band: {appraisal_doc.rating_band}). Please review and Accept or Request PERC Review."
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_dispute_raised(appraisal_doc, reviewer_user, reason):
	"""Employee disputes score -> notify reviewer"""
	emp_name = appraisal_doc.get("employee_name") or appraisal_doc.get("employee")
	title = f"Appraisal Dispute Raised: {emp_name}"
	subject = f"Dispute Alert: Appraisal Score Disputed by {emp_name}"
	desc_reason = f" Reason: '{reason}'" if reason else ""
	description = f"{emp_name} has raised a dispute regarding their supervisor's appraisal scoring.{desc_reason} Your intervention as Reviewer is required."
	return send_in_app_notification(
		for_user=reviewer_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_appraisal_locked(appraisal_doc, employee_user, final_score):
	"""Appraisal locked -> notify employee"""
	score_str = f"{final_score:.2f}" if (final_score is not None and isinstance(final_score, (int, float))) else str(final_score or "")
	title = f"Appraisal Finalized & Locked ({appraisal_doc.name})"
	subject = f"Completed: Appraisal Finalized ({appraisal_doc.name})"
	description = f"Your performance appraisal ({appraisal_doc.name}) has been officially finalized, verified, and locked. Final Score: {score_str}."
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def get_hr_users():
	"""Helper to get all active HR Admin and HR Manager users."""
	users = frappe.get_all(
		"Has Role",
		filters={"role": ["in", ["PMS HR Admin"]], "parenttype": "User"},
		pluck="parent"
	)
	active_users = []
	for u in set(users):
		if frappe.db.get_value("User", u, "enabled"):
			active_users.append(u)
	if not active_users and frappe.db.exists("User", "hr.admin@gdl.bt"):
		active_users.append("hr.admin@gdl.bt")
	return active_users


def notify_in_app_plan_disagreed_hr(appraisal_doc):
	"""Employee submits plan with goal disagreement -> notify HR Admin / HR Manager to involve support"""
	emp_name = appraisal_doc.get("employee_name") or appraisal_doc.get("employee")
	emp_id = appraisal_doc.get("employee")
	title = f"Plan Disagreement Alert: {emp_name}"
	subject = f"Action Required: Performance Plan Disagreement by {emp_name} ({emp_id})"
	description = f"{emp_name} ({emp_id}) has submitted their Performance Plan ({appraisal_doc.name}) indicating disagreement with the proposed goals. HR support is requested to assist in finalizing the performance plan with the Reviewer and Supervisor."
	notified = 0
	for hr_user in get_hr_users():
		send_in_app_notification(
			for_user=hr_user,
			title=title,
			description=description,
			document_type="PMS Appraisal",
			document_name=appraisal_doc.name,
			subject=subject,
			dedupe=False
		)
		notified += 1
	return notified


def notify_in_app_plan_approved_pending_agreement(appraisal_doc, employee_user):
	"""Reviewer approved plan but agreement declaration is pending -> notify employee with link"""
	rev_name = appraisal_doc.get("reviewer_name") or appraisal_doc.get("reviewer_snapshot") or "Reviewer"
	title = f"Action Required: Confirm Plan Agreement ({appraisal_doc.name})"
	subject = f"Action Required: Confirm Agreement for Approved Performance Plan ({appraisal_doc.name})"
	description = f"Your Performance Plan ({appraisal_doc.name}) has been approved by Reviewer {rev_name}. Please review the finalized goals and click here to tick the agreement declaration: 'I have discussed and understood the Performance Plan above and agree to the goals on which my performance would be evaluated.'"
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type="PMS Appraisal",
		document_name=appraisal_doc.name,
		subject=subject,
		dedupe=False
	)


def notify_in_app_perc_requested(appraisal_doc, perc_case_name, justification):
	"""Employee escalates appraisal to PERC -> notify HR Admin, Supervisor, and Reviewer."""
	emp_name = appraisal_doc.get("employee_name") or appraisal_doc.get("employee")
	emp_id = appraisal_doc.get("employee")
	title = f"PERC Review Requested: {emp_name}"
	subject = f"PERC Escalation Alert: {emp_name} ({emp_id}) - {perc_case_name}"
	description = (
		f"{emp_name} ({emp_id}) has requested a formal PERC review for appraisal {appraisal_doc.name} "
		f"(Case: {perc_case_name}). Justification: '{justification}'. Please schedule a PERC Committee hearing."
	)
	notified = 0
	seen_users = set()

	for hr_user in get_hr_users():
		if hr_user in seen_users:
			continue
		seen_users.add(hr_user)
		send_in_app_notification(
			for_user=hr_user,
			title=title,
			description=description,
			document_type="PERC Case",
			document_name=perc_case_name,
			subject=subject,
			dedupe=False
		)
		notified += 1

	sup_user = _get_employee_user_id(appraisal_doc.get("supervisor_snapshot"))
	rev_user = _get_employee_user_id(appraisal_doc.get("reviewer_snapshot"))
	lead_desc = (
		f"{emp_name} ({emp_id}) has requested a formal PERC review for appraisal {appraisal_doc.name} "
		f"(Case: {perc_case_name}). Justification: '{justification}'."
	)
	for lead_user in (sup_user, rev_user):
		if not lead_user or lead_user in seen_users:
			continue
		seen_users.add(lead_user)
		send_in_app_notification(
			for_user=lead_user,
			title=title,
			description=lead_desc,
			document_type="PMS Appraisal",
			document_name=appraisal_doc.name,
			subject=subject,
			dedupe=False
		)
		notified += 1

	return notified


def notify_in_app_amendment_window_opened(appraisal_doc, employee_user, amendment_name=None):
	"""Amendment window opened -> notify employee to add details & submit amendment"""
	if not employee_user:
		return None
	cycle_label = getattr(appraisal_doc, "cycle_name", None) or getattr(appraisal_doc, "cycle", "") or ""
	target_dt = "PMS Plan Amendment" if amendment_name else "PMS Appraisal"
	target_dn = amendment_name or appraisal_doc.name
	title = f"Plan Amendment Window Open ({target_dn})"
	subject = f"Action Required: Plan Amendment Window Opened ({appraisal_doc.name})"
	description = (
		f"HR Admin has opened the Plan Amendment window for your Performance Plan ({appraisal_doc.name}"
		+ (f", Cycle: {cycle_label}" if cycle_label else "")
		+ "). "
		+ (
			f"Draft amendment {amendment_name} is ready — please add your details and submit for approval."
			if amendment_name
			else "Please create/open your Plan Amendment to add details and submit for approval."
		)
	)
	return send_in_app_notification(
		for_user=employee_user,
		title=title,
		description=description,
		document_type=target_dt,
		document_name=target_dn,
		subject=subject,
		dedupe=True
	)


PMS_NOTIFICATION_DOCTYPES = {
	"PMS Appraisal",
	"PMS Appraisal Cycle",
	"PMS Plan Amendment",
	"PMS Calendar",
	"PERC Case",
	"PMS Grade Group",
	"PMS Manage Competencies",
}


@frappe.whitelist()
def get_scoped_notification_logs(limit=20, pms_only=0):
	"""Return Notification Logs scoped to PMS DocTypes when inside GDL PMS, or non-PMS outside."""
	limit_int = max(1, min(int(limit or 20), 100))
	want_pms = bool(int(pms_only or 0))

	# Fetch a wider batch so filtering still yields up to `limit_int` items without touching Frappe core
	logs = frappe.db.get_list(
		"Notification Log",
		fields=["*"],
		limit=limit_int * 4,
		order_by="creation desc",
	)

	filtered = []
	for log in logs:
		is_pms = log.get("document_type") in PMS_NOTIFICATION_DOCTYPES
		if (want_pms and is_pms) or (not want_pms and not is_pms):
			filtered.append(log)
			if len(filtered) >= limit_int:
				break

	user_info = frappe._dict()
	for user in {log.get("from_user") for log in filtered if log.get("from_user")}:
		frappe.utils.add_user_info(user, user_info)

	return {"notification_logs": filtered, "user_info": user_info}

