frappe.ui.form.on("PMS Settings", {
	after_save(frm) {
		frappe.show_alert({
			message: __("PMS Settings saved. Refreshing page to apply new app icon & title..."),
			indicator: "green"
		});
	}
});
