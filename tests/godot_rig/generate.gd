@tool
extends EditorPlugin

const INDEX := "res://bundle/index.json"


func _enter_tree() -> void:
	if "--build-test-rig" in OS.get_cmdline_user_args():
		_generate.call_deferred()


func _generate() -> void:
	var editor := get_tree()
	# Both plugins have entered the editor by the first idle frame.
	await editor.process_frame
	var plugin
	for candidate in get_parent().get_children():
		if candidate.get_script() == load("res://addons/spritecut_rig/plugin.gd"):
			plugin = candidate
			break
	if not plugin:
		editor.quit(1)
		return
	plugin._open_source()
	plugin.source.hide()
	plugin.source.file_selected.emit(INDEX)
	for radius: int in [0, 2]:
		plugin.blend.value = radius
		plugin.settings.confirmed.emit()
		plugin.settings.hide()
		var path := "res://rig%d.tscn" % radius
		plugin.destination.hide()
		plugin.destination.file_selected.emit(path)
		await editor.process_frame
		if not FileAccess.file_exists(path) or plugin.message.visible:
			printerr(plugin.message.dialog_text)
			editor.quit(1)
			return
	plugin.destination.file_selected.emit("res://rig0.tscn")
	if not plugin.message.visible or not "already exists" in plugin.message.dialog_text:
		editor.quit(1)
		return
	plugin.message.hide()
	plugin.index.parts[2].parent = "tip"
	plugin.destination.file_selected.emit("res://invalid.tscn")
	if FileAccess.file_exists("res://invalid.tscn") or not "cyclic" in plugin.message.dialog_text:
		editor.quit(1)
		return
	plugin.message.hide()
	editor.quit()
