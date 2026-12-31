import frappe
from frappe.model.document import Document

DEFAULT_PMS_LOGO = "/assets/gdl_pms/pms_logo.svg"


class PMSSettings(Document):
	def on_update(self):
		logo_url = self.app_logo or DEFAULT_PMS_LOGO
		title = (self.app_title or "PMS").strip() or "PMS"

		if frappe.db.exists("Desktop Icon", "GDL PMS"):
			frappe.db.set_value(
				"Desktop Icon",
				"GDL PMS",
				{"label": title, "icon_image": self.app_logo or "", "logo_url": logo_url},
				update_modified=False,
			)
		if frappe.db.exists("Workspace Sidebar", "GDL PMS"):
			frappe.db.set_value("Workspace Sidebar", "GDL PMS", "title", title, update_modified=False)

		frappe.clear_cache()
