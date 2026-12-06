# Copyright (c) 2026, GDL and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import flt, today

def _is_perc_admin(user=None):
    if not user:
        user = frappe.session.user
    if user == "Administrator":
        return True
    roles = set(frappe.get_roles(user))
    return bool(roles.intersection({"PMS HR Admin", "HR Admin", "HR Manager", "System Manager"}))


class PERCCase(Document):
    def validate(self):
        if not self.flags.ignore_permissions and not _is_perc_admin():
            frappe.throw("Only HR Admin is allowed to create or modify a PERC Case.")

        if not self.is_new() and frappe.db.get_value("PERC Case", self.name, "status") == "Resolved":
            frappe.throw("This PERC Case is already Resolved and cannot be modified.")

        if self.final_score is not None and self.final_score != "":
            score = flt(self.final_score)
            if score < 0 or score > 100:
                frappe.throw("Final Score must be between 0 and 100.")

        if self.status == "Resolved":
            if self.final_score is None or self.final_score == "":
                frappe.throw("Final Score is mandatory when resolving a PERC Case.")
            if not self.hearing_date:
                self.hearing_date = today()
            if not self.minutes_attachment:
                frappe.throw("Signed PERC Meeting Minutes / Decision Letter (Minutes Attachment) is mandatory when resolving a PERC Case.")

    def on_update(self):
        if self.status == "Resolved" and self.final_score is not None and self.appraisal:
            from gdl_pms.scoring_engine import apply_perc_override
            apply_perc_override(self.appraisal, flt(self.final_score))


def get_permission_query_conditions(user):
    if not user:
        user = frappe.session.user

    if _is_perc_admin(user):
        return ""

    employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
    if not employee:
        return "1=2"

    return f"`tabPERC Case`.raised_by = {frappe.db.escape(employee)}"


def has_permission(doc, ptype="read", user=None):
    if not user:
        user = frappe.session.user

    if _is_perc_admin(user):
        return True

    if ptype != "read":
        return False

    employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
    if not employee:
        return False

    return doc.raised_by == employee
